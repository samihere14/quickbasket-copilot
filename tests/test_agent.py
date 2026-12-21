from langchain_core.messages import AIMessage, HumanMessage

from copilot.agent import TOOL_NAMES, build_agent
from copilot.logs import summarize_logs
from copilot.store import Store
from tests.fakes import FakeChatModel


def test_R24_tool_names_contract():
    assert TOOL_NAMES == [
        "get_order",
        "find_products",
        "check_refund",
        "issue_refund",
        "create_ticket",
    ]


def test_R25_agent_calls_get_order_and_logs_tool_call(tmp_path):
    store = Store(data_dir="data", today="2026-12-21")
    log_path = tmp_path / "copilot.jsonl"
    model = FakeChatModel(
        replies=[
            AIMessage(
                content="",
                tool_calls=[{"name": "get_order", "args": {"order_id": "qb 1001"}, "id": "call_1"}],
            ),
            AIMessage(content="Your order QB-1001 was delivered on 2026-12-20."),
        ]
    )
    agent = build_agent(model=model, store=store, log_path=log_path)
    result = agent.invoke(
        {"messages": [HumanMessage(content="Where is qb 1001?")]},
        config={"configurable": {"thread_id": "chat-1"}},
    )
    assert "QB-1001" in result["messages"][-1].content
    # Confirm system prompt includes policies
    first_call_msgs = model.seen[0]
    assert "QuickBasket store policies" in str(first_call_msgs[0].content)
    summary = summarize_logs(log_path)
    assert summary["tool_calls"] == 1
    assert summary["tool_errors"] == 0


def test_R26_threads_do_not_share_memory(tmp_path):
    store = Store(data_dir="data", today="2026-12-21")
    log_path = tmp_path / "copilot.jsonl"
    model = FakeChatModel(replies=[AIMessage(content="Hello A"), AIMessage(content="Hello B")])
    agent = build_agent(model=model, store=store, log_path=log_path)

    agent.invoke(
        {"messages": [HumanMessage(content="My secret word is mango")]},
        config={"configurable": {"thread_id": "thread-a"}},
    )
    agent.invoke(
        {"messages": [HumanMessage(content="Hi from B")]},
        config={"configurable": {"thread_id": "thread-b"}},
    )
    second_call_text = str(model.seen[1])
    assert "mango" not in second_call_text


def test_R28_broken_tool_does_not_crash_and_logs_error(tmp_path):
    class BrokenStore(Store):
        def get_order(self, order_id):
            raise RuntimeError("Database offline")

    store = BrokenStore(data_dir="data", today="2026-12-21")
    log_path = tmp_path / "copilot.jsonl"
    model = FakeChatModel(
        replies=[
            AIMessage(
                content="",
                tool_calls=[{"name": "get_order", "args": {"order_id": "QB-1001"}, "id": "call_1"}],
            ),
            AIMessage(content="Sorry, I ran into a problem. Would you like me to create a ticket?"),
        ]
    )
    agent = build_agent(model=model, store=store, log_path=log_path)
    result = agent.invoke(
        {"messages": [HumanMessage(content="Check QB-1001")]},
        config={"configurable": {"thread_id": "chat-err"}},
    )
    assert "ticket" in result["messages"][-1].content.lower()
    summary = summarize_logs(log_path)
    assert summary["tool_calls"] == 1
    assert summary["tool_errors"] == 1
    assert summary["errors"] == 1
import json
from pathlib import Path

from langchain.agents import create_agent
from langchain_core.messages import HumanMessage, ToolMessage
from langchain_core.tools import tool

from copilot import config
from tests.fakes import FakeChatModel


def test_S7_data_files_load():
    data_dir = Path("data")
    orders = json.loads((data_dir / "orders.json").read_text(encoding="utf-8"))
    products = json.loads((data_dir / "products.json").read_text(encoding="utf-8"))
    assert len(orders) == 25
    assert len(products) == 20


def test_S7_fake_model_calls_one_tool_in_agent():
    @tool
    def ping(word: str) -> str:
        """Echo a word."""
        return f"pong:{word}"

    fake = FakeChatModel(
        replies=[
            {"tool_call": ("ping", {"word": "chai"})},
            "Done.",
        ]
    )
    agent = create_agent(model=fake, tools=[ping])
    result = agent.invoke({"messages": [HumanMessage(content="test")]})

    tool_msgs = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert len(tool_msgs) == 1
    assert tool_msgs[0].content == "pong:chai"
    assert result["messages"][-1].content == "Done."
    assert len(fake.seen) == 2


def test_S7_settings_read_from_env(monkeypatch):
    monkeypatch.setenv("STORE_TODAY", "2026-12-25")
    assert config.store_today() == "2026-12-25"

    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.setenv("MODEL", "google_genai:gemini-3.1-flash-lite")
    monkeypatch.setattr(config, "load_dotenv", lambda: None)

    try:
        config.get_model()
        assert False, "expected RuntimeError when GOOGLE_API_KEY is missing"
    except RuntimeError as exc:
        assert "GOOGLE_API_KEY" in str(exc)
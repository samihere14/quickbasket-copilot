from pathlib import Path

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from api.main import create_app


class FakeHelpSearch:
    def __init__(self, response: dict | None = None):
        self.response = response or {
            "found": True,
            "results": [
                {
                    "text": "The delivery fee is Rs 150 per order. Free over Rs 5,000.",
                    "source": "Delivery times and fees > Delivery fee",
                    "file": "03-delivery-times-and-fees.md",
                    "score": 0.85,
                }
            ],
            "error": None,
        }
        self.queries: list[str] = []

    def search(self, query: str) -> dict:
        self.queries.append(query)
        return self.response


class ScriptedApiModel:
    """Minimal offline chat model compatible with create_agent and bind_tools."""

    def __init__(self, replies: list[AIMessage]):
        self._replies = list(replies)
        self.bound_tools: list[str] = []

    def bind_tools(self, tools, **kwargs):
        self.bound_tools = [t.name for t in tools]
        return self

    def invoke(self, messages, config=None, **kwargs):
        if self._replies:
            return self._replies.pop(0)
        return AIMessage(content="Default reply.")

    def __call__(self, messages, config=None, **kwargs):
        return self.invoke(messages, config=config, **kwargs)


def test_A1_A2_A4_customer_agent_search_help_streams_and_audits(tmp_path: Path):
    model = ScriptedApiModel(
        [
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "call_1",
                        "name": "search_help",
                        "args": {"query": "How much is delivery?"},
                    }
                ],
            ),
            AIMessage(
                content="Delivery fee is Rs 150 (Source: Delivery times and fees > Delivery fee)."
            ),
        ]
    )
    help_search = FakeHelpSearch()
    app = create_app(
        model=model,
        help_search=help_search,
        data_dir="data",
        log_path=tmp_path / "copilot.jsonl",
    )

    with TestClient(app) as client:
        thread = client.post("/api/threads")
        assert thread.status_code == 200
        thread_id = thread.json()["thread_id"]

        resp = client.post(
            f"/api/threads/{thread_id}/messages",
            json={"text": "How much is delivery?"},
        )
        assert resp.status_code == 200
        assert "Rs 150" in resp.text
        assert "search_help" in model.bound_tools
        assert help_search.queries == ["How much is delivery?"]

        audit = client.get(f"/api/threads/{thread_id}/audit")
        assert audit.status_code == 200
        events = audit.json()
        assert any(
            e.get("event") == "tool_call" and e.get("tool") == "search_help"
            for e in events
        )


def test_A3_default_without_help_search_keeps_phase1_agent(tmp_path: Path):
    model = ScriptedApiModel([AIMessage(content="Hello from default agent.")])
    app = create_app(
        model=model,
        data_dir="data",
        log_path=tmp_path / "copilot.jsonl",
    )

    with TestClient(app) as client:
        thread = client.post("/api/threads")
        thread_id = thread.json()["thread_id"]

        resp = client.post(
            f"/api/threads/{thread_id}/messages",
            json={"text": "Hi"},
        )
        assert resp.status_code == 200
        assert "search_help" not in model.bound_tools
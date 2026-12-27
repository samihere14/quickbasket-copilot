# Feature 06: API Customer Agent Wiring

- **Status:** In Progress
- **Branch:** `feature/06-api-customer-agent`

## Goal
Wire `build_customer_agent` and `HelpSearch` into the FastAPI backend (`api/service.py` and `api/main.py`) so the API can serve the RAG-enabled Customer Agent while keeping existing Phase 1 behavior as the default when no `help_search` is supplied.

## Rules (A1–A5)
- **A1 (Optional Injection):** `CopilotService.__init__` and `create_app` accept an optional `help_search` parameter (`None` by default).
- **A2 (Customer Agent Selection):** When `help_search` is provided, `CopilotService` builds the agent using `build_customer_agent(model=..., store=..., help_search=..., log_path=...)`.
- **A3 (Backward Compatibility):** When `help_search` is `None`, `CopilotService` keeps using `build_agent(...)` so all existing `api/tests/test_api.py` tests pass unchanged.
- **A4 (Streaming & Tool Logging):** `search_help` tool calls flow through the existing SSE streaming endpoint (`POST /api/threads/{thread_id}/messages`) and appear in the thread audit log (`GET /api/threads/{thread_id}/audit`).
- **A5 (Real Mode Support):** In `COPILOT_MODE=real`, `create_app` builds `HelpSearch` from `get_vector_client()` and `get_embeddings()` when `help_search` is not explicitly passed.

## Out of Scope
- Changing frontend UI code or Phase 1 `copilot/agent.py`.
- Calling real Qdrant or real Gemini in unit tests.
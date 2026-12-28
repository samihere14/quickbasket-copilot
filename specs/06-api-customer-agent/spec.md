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
- **A6 (Customer Login):** `POST /api/login` checks customer ID and the phone's last four digits; all invalid credentials return the same 401 message. Five failures for one ID in ten minutes lock it for ten minutes with 429.
- **A7 (Session Authentication):** Successful login returns an unguessable bearer token. Chat and ticket requests require it; logout invalidates it.
- **A8 (Session-Bound Data):** Customer data access is scoped to the authenticated customer, never to an ID supplied in chat text or tool arguments.
- **A9 (Customer Routes and Rate Limit):** `POST /api/chat` returns reply, sources, and an optional ticket; `GET /api/tickets` returns only that customer's tickets. More than 20 messages in ten minutes returns 429.
- Phase 2 security requirements G13–G18 are defined in `specs/08-phase2-guardrails-and-evals/spec.md` and must be exercised by offline API/agent tests.

## Out of Scope
- Changing frontend UI code or Phase 1 `copilot/agent.py`.
- Calling real Qdrant or real Gemini in unit tests.
- Replacing the existing Phase 1 staff thread, streaming, or approval endpoints.
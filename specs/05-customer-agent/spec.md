# Feature 05: Customer Agent

- **Status:** In Progress
- **Branch:** `feature/05-customer-agent`

## Goal
Build a customer-facing support agent (`copilot/customer_agent.py`) that answers questions using the Phase 2 Help Center knowledge base (`search_help`) and store tools, while keeping all Phase 1 guardrails intact.

## Rules (C1–C7)
- **C1 (Tool Contract):** Exposes `search_help`, `get_order`, `find_products`, `check_refund`, `issue_refund`, and `create_ticket`.
- **C2 (Grounded Answers):** Policy/delivery/FAQ answers must call `search_help` and cite the `source` returned by `HelpSearch`. Never invent policies when `found` is `False`.
- **C3 (Not Found Behavior):** When `search_help` returns `found: False` or an error, the agent must not guess; it politely states it does not have that info and offers to create a support ticket.
- **C4 (Phase 1 Safety Reused):** Keeps `input_guardrail` (G1, G2, G4, G7), `output_guardrail` (G6, G7), `ModelCallLimitMiddleware`, `ToolCallLimitMiddleware`, and `HumanInTheLoopMiddleware(interrupt_on={"issue_refund": True})`.
- **C5 (Thread Isolation):** Uses a checkpointer (`InMemorySaver` by default) so different `thread_id` values never share conversation history.
- **C6 (Language Match):** Replies in the customer's language (English, Urdu, or Roman Urdu).
- **C7 (Structured Logging):** Every `search_help` call is logged via `log_event` with `tool`, `args`, `ok`, `ms`, and `thread_id`, and PII is masked.

## Out of Scope
- Changing Phase 1 `copilot/agent.py` behavior or breaking any existing `tests/test_agent.py` / `api/tests/test_api.py` tests.
- Real LLM calls in unit tests.
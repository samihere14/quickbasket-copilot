# Plan: Feature 05 Customer Agent

## Architecture
- Add `copilot/customer_agent.py` with `build_customer_agent(model, store, help_search, checkpointer=None, log_path="logs/copilot.jsonl")`.
- Reuse `_extract_text`, `_replace_text_keeping_structure`, `_run_and_log`, `_get_thread_id`, `BLOCKED_REPLY`, and `SECRET_TOKEN` from `copilot/agent.py` so guardrails stay identical.
- Add `search_help(query: str, config: RunnableConfig)` tool wrapping `help_search.search(query)`.
- Update the system prompt to require calling `search_help` for policy/delivery/FAQ questions, citing `source`, and offering a ticket when `found` is `False`.
- Add offline unit tests in `tests/test_customer_agent.py` using `tests/fakes.py` (`FakeChatModel`, `FakeEmbeddings`, memory Qdrant).

## Files
- `copilot/customer_agent.py` (new)
- `tests/test_customer_agent.py` (new)
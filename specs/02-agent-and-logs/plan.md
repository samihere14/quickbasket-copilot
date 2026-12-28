# Plan: Feature 2 — Support chat agent and logs

## Files to Create
1. `copilot/logs.py`
   - `log_event(path, event, level="INFO", **fields) -> dict`
   - `summarize_logs(path) -> dict`
   - `read_last_logs(path, limit=20) -> list[dict]` (helper for CLI)
   - Recursive PII masking helper for strings, dicts, and lists.
2. `copilot/agent.py`
   - `TOOL_NAMES = ["get_order", "find_products", "check_refund", "issue_refund", "create_ticket"]`
   - `build_agent(model, store, checkpointer=None, log_path="logs/copilot.jsonl")`
   - Wrap each tool to call `store`, measure `ms`, catch exceptions (R28), and log `tool_call` / `error`.
   - Load `data/policies.md` into the system prompt.
   - Use LangChain 1.x `create_agent` with `InMemorySaver` fallback.
3. `copilot/cli.py`
   - `python -m copilot.cli chat`
   - `python -m copilot.cli logs`
   - `python -m copilot.cli logs --last 20`
4. `tests/test_logs.py` & `tests/test_agent.py`
   - 8+ tests using `tmp_path` and `tests/fakes.py` (no real API calls).
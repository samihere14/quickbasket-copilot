# Feature 2: Support chat agent and logs

## Goal
Build the JSON Lines logging system (`copilot/logs.py`), the LangChain support chat agent with 5 tools and policies (`copilot/agent.py`), and the terminal CLI (`copilot/cli.py`), covering R24–R29 and L1–L8.

## Requirements & Acceptance Criteria

### Agent (`copilot/agent.py`)
- **R24**: Exactly these 5 tools (`TOOL_NAMES`):
  - `get_order(order_id: str)`
  - `find_products(query: str)`
  - `check_refund(order_id: str, sku: str, reason: str)`
  - `issue_refund(order_id: str, sku: str, reason: str)` (approval added in Feature 3 / G8)
  - `create_ticket(summary: str, category: str, priority: str, order_id: str = None)`
- **R25**: System instructions include `data/policies.md` and behavior rules: use tools for every order fact, never invent data, check refund eligibility before promising, reply in customer's language (English, Urdu, Roman Urdu), talk only about QuickBasket, create a ticket when unable to resolve.
- **R26**: Per-thread conversation memory using LangGraph `InMemorySaver` (when `checkpointer=None`). Different `thread_id`s share nothing.
- **R27**: Terminal chat shows which tools are running; reply prints only after the full turn completes; `new` starts a new chat, `exit` ends.
- **R28**: Broken tool errors are caught, logged as `error`, and returned cleanly so the agent apologizes, offers a ticket, and never crashes.
- **R29**: Model and API key are never hardcoded; `build_agent` uses the `model` passed in.

### Logs (`copilot/logs.py`)
- **L1**: One JSON Lines file (`logs/copilot.jsonl` by default), one JSON object per line.
- **L2**: Every line includes `time` (ISO), `level` (`INFO`, `WARNING`, `ERROR`), `event`, and `thread_id` (when applicable).
- **L3**: Events: `message_in`, `message_out`, `tool_call`, `approval` (`INFO`); `guardrail_blocked`, `prompt_leak_blocked`, `chat_flagged` (`WARNING`); `error` (`ERROR`).
- **L4**: PII masked in every string (including nested dicts/lists) using `mask_pii`. API keys never logged. Message `text` truncated to 500 chars (`guardrail_blocked` text to 200 chars).
- **L5**: `tool_call` records `tool`, `args` (masked), `ok` (bool), and `ms` (milliseconds).
- **L6**: `approval` records `tool`, `decision` (`approve`, `reject`, `auto`), and `reason`.
- **L7**: `summarize_logs(path)` returns exact keys: `messages_in`, `messages_out`, `tool_calls`, `tool_errors`, `blocked`, `refunds_approved`, `refunds_rejected`, `errors`. Missing file returns all zeros.
- **L8**: CLI commands `logs` (summary) and `logs --last N` (last N entries, human-readable).
# Plan: Feature 06 API Customer Agent Wiring

## Architecture
- Preserve the existing Phase 1 routes and `CopilotService` behavior.
- `api/main.py`: Add authenticated customer login, logout, chat, and tickets routes alongside the staff routes. Keep session, login-window, and per-customer message-window state in the app instance.
- Scope each customer's agent tools to that customer's order IDs and ticket IDs. Use a customer-qualified chat thread ID so identical chat IDs cannot cross customer histories.
- Keep model and help-search injection available for offline tests; real-mode dependencies continue to come from `copilot/config.py`.
- `tests/`: Add offline tests for route authentication, ownership, rate limiting, lockout, prompt-data handling, refund-call limits, and secret non-disclosure.

## Files
- `api/main.py` (update)
- `tests/test_customer_api.py` (new)
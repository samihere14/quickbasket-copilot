# Plan: Feature 06 API Customer Agent Wiring

## Architecture
- `api/service.py`: Add `help_search: Any | None = None` to `CopilotService.__init__`. Use `build_customer_agent` if `help_search is not None`, otherwise `build_agent`.
- `api/main.py`: Add `help_search: Any | None = None` to `create_app`. Add `_build_help_search()` helper that returns `HelpSearch(...)` when `COPILOT_MODE=real` and `None` otherwise.
- `api/tests/test_api_customer_agent.py`: Add offline API tests using `FakeHelpSearch` and `ScriptedFakeChatModel` verifying A1–A4.

## Files
- `api/service.py` (update)
- `api/main.py` (update)
- `api/tests/test_api_customer_agent.py` (new)
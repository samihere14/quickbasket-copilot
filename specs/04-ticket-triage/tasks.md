# Tasks: Bonus ticket triage

- Plan: specs/04-ticket-triage/plan.md

- [x] 1 (R19–R23): Write offline tests using `tests/fakes.py` | Files: `tests/test_triage.py` | Done when: tests cover schema, ID recovery, escalation, whole-word matching, and summary truncation.
- [x] 2 (R19–R23): Implement structured triage and Python rules | Files: `copilot/triage.py` | Done when: focused triage tests pass.
- [x] 3 (R19): Add the standalone CLI command | Files: `copilot/cli.py` | Done when: the command prints structured JSON and existing CLI commands remain available.
- [x] Last: run `.venv\Scripts\python.exe -m pytest -q`, set the spec status to Done | Done when: all tests are green.

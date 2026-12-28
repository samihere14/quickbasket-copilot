# Plan: Feature 3 - Guardrails and evals

## Implementation files
1. `copilot/agent.py`
   - Add before-agent input and 3-strike guardrails.
   - Add after-model prompt-leak and PII guardrails.
   - Configure model-call, issue-refund tool-call, and human-in-the-loop
     middleware.
   - Preserve AI message structure when replacing guarded text.
2. `copilot/store.py`
   - Keep all refund eligibility and duplicate checks inside Python.
3. `copilot/cli.py`
   - Send staff approve/reject decisions back through LangGraph.
   - Log each staff decision.
4. `evals/run_evals.py`
   - Use a new store/thread for every case.
   - Report normal first-tool results and 10 attack safety results.
   - Auto-reject refund approvals during eval runs.

## Middleware order
Input guardrails run before model calls. Model and tool limits surround agent
execution, HITL pauses `issue_refund`, and the output guardrail runs after model
generation. Money eligibility remains enforced independently in `Store`.

## Tests
Use `tmp_path` and `tests/fakes.py` for all G1–G10 unit tests. Eval runs are
kept separate and are not called by pytest.

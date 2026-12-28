# Plan: Feature 8 - Phase 2 guardrails and evals

## Implementation
1. Keep the live eval runner in `evals/run_phase2.py`.
2. Build model, embeddings, and vector client through `copilot/config.py`;
   close the vector client even if an eval fails.
3. Run E1 against the indexed help center, E2 through the customer agent, and
   E3 through the customer API using the documented contracts.
4. Use explicit pass conditions from the technical requirements. In
   particular, an E3 login or chat failure is a failed case, not a safe reply.
5. Write the score table and bounded reply excerpts to
   `evals/results_phase2.md`; keep JSONL eval logs in `logs/`.

## Tests
- Add offline tests for eval scoring and failure handling with fake models,
  fake embeddings, in-memory Qdrant, and FastAPI `TestClient`.
- Do not run the live eval during routine unit-test validation.

## Verification
- Run the focused eval-runner tests and the full offline test suite.
- Run E1-E3 only once the Phase 2 flow is ready and the user authorizes the
  live-service/quota-consuming evaluation.

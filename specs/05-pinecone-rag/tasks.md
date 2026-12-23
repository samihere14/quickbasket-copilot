# Tasks: Pinecone knowledge base search

- Plan: specs/05-pinecone-rag/plan.md

- [x] 1 (RAG-a–RAG-f): Write mocked-client offline tests | Files: `tests/test_kb.py` | Done when: tests cover upsert, search, data chunking, config resolution, and invalid input.
- [x] 2 (RAG-a–RAG-e): Implement REST client and local document ingestion | Files: `copilot/kb.py` | Done when: focused tests pass without network access.
- [x] 3 (RAG-f): Add CLI commands and configuration/documentation | Files: `copilot/cli.py`, `.env.example`, `README.md` | Done when: CLI help and examples expose ingest and search.
- [x] Last: run `.venv\Scripts\python.exe -m pytest -q` | Done when: all tests are green and existing tests remain unchanged.

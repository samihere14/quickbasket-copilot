# Plan: Pinecone knowledge base search

- Spec: specs/05-pinecone-rag/spec.md

## 1. Approach
Use the already-installed `requests` dependency to call Pinecone's documented
Documents API REST endpoints, avoiding an undeclared package install. Resolve an
index name to a host only when a host is not configured. Keep credentials loaded
from `.env` at operation time and isolate HTTP operations behind a small client
that tests can replace with a fake. Build deterministic records from markdown
and text files under `data/`, and expose ingestion and text search under a
separate `kb` CLI command.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `specs/05-pinecone-rag/spec.md` | New | Records requirements and acceptance criteria |
| `specs/05-pinecone-rag/plan.md` | New | Records implementation and test approach |
| `specs/05-pinecone-rag/tasks.md` | New | Tracks test-first work |
| `copilot/kb.py` | New | Pinecone REST client, record upsert/search, local chunking |
| `copilot/cli.py` | Changed | Adds `kb ingest` and `kb search` commands |
| `.env.example` | Changed | Documents placeholder Pinecone settings |
| `README.md` | Changed | Documents setup and terminal commands |
| `tests/test_kb.py` | New | Offline unit tests using a mocked Pinecone client |

## 3. Data
Ingest records contain only `_id`, `title`, and `chunk_text`, and are written
under the `policies` namespace. Example:
`{"_id":"policies-<stable-hash>","title":"Refunds","chunk_text":"Only delivered orders can get a refund."}`

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `load_documents` | data folder, optional chunk size | list of deterministic records | RAG-c |
| `PineconeClient.upsert_documents` | namespace, documents | API response JSON | RAG-a |
| `PineconeClient.search` | namespace, text query, top_k, fields | API response JSON | RAG-b |
| `upsert_documents` | records | API response JSON | RAG-a, RAG-e |
| `search_kb` | query, top_k=3 | matching title/text/score dictionaries | RAG-b, RAG-e |
| `ingest_data` | data folder | upsert response or empty result | RAG-c |

## 5. Screens
`python -m copilot.cli kb ingest` indexes text in `data/`.
`python -m copilot.cli kb search "refund delivery window"` prints JSON matches.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_RAG_upsert_uses_integrated_embedding_record_fields` | RAG-a | `tests/test_kb.py` |
| `test_RAG_search_returns_title_text_and_score` | RAG-b | `tests/test_kb.py` |
| `test_RAG_load_documents_chunks_markdown_and_text` | RAG-c | `tests/test_kb.py` |
| `test_RAG_index_name_resolves_to_host` | RAG-d | `tests/test_kb.py` |
| `test_RAG_missing_credentials_raise_clear_error` | RAG-e | `tests/test_kb.py` |
| `test_RAG_invalid_search_arguments_are_rejected` | RAG-e | `tests/test_kb.py` |

## 7. Risks
- The document-schema index requires the Documents API, JSON document batches, and API version `2026-07` or later; the mocked transport test asserts the `2026-10` request headers and payload.
- Search matches return requested fields at the top level; normalization follows that response shape.
- Index-name resolution requires a control-plane network call; direct host configuration avoids this extra request.

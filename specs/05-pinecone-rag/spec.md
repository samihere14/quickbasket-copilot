# Spec: Pinecone knowledge base search

- Feature: Pinecone integrated-embedding knowledge base
- Status: Done

## 1. Goal
Allow staff to index approved local policy and FAQ text and search it by meaning
from the terminal. The search results provide concise source passages and scores.

## 2. User stories
- As support staff, I want local policy documents indexed without managing vectors, so that policy text can be retrieved with semantic search.
- As support staff, I want to test knowledge-base searches from the terminal, so that I can verify the index content.

## 3. Rules
- Use the existing `quickbasket-kb` integrated-embedding index and its `chunk_text` field for embeddings, with `title` stored for result context.
- Authenticate with `PINECONE_API_KEY` and target the configured `PINECONE_HOST` or resolve the configured `PINECONE_INDEX`.
- Use the Documents API for the document-schema index, with API version `2026-10`.
- Upsert document records with `_id`, `title`, and `chunk_text` into the `policies` namespace.
- Search the integrated-embedding `chunk_text` field and return `title`, `chunk_text`, and score for each match.
- Read only markdown/text files in `data/`, chunk readable content into titled records, and leave all existing data files unchanged.
- Provide terminal commands to ingest data and search the index.
- Unit tests use a mocked Pinecone transport and never require credentials or network access.

## 4. Acceptance criteria
- RAG-a: Given valid document records, when upsert is called, then the documents are sent as JSON to the Documents API in the `policies` namespace using integrated embedding.
- RAG-b: Given a search query, when search is called, then the Documents API embeds it against `chunk_text` and returns only title, chunk text, and score for each hit.
- RAG-c: Given local markdown/text files, when documents are built, then content is split cleanly into deterministic titled records.
- RAG-d: Given an index host, when the client is configured, then data operations use that host; given only an index name, then the host is resolved through Pinecone's control plane.
- RAG-e: Given missing configuration or an unsuccessful HTTP response, when an operation runs, then a clear error is raised and not converted to an empty success.
- RAG-f: Given terminal use, when `kb ingest` or `kb search` is called, then the appropriate operation runs and prints its results.

## 5. Edge cases
- Empty or whitespace-only search queries and invalid `top_k` values are rejected.
- Empty documents are rejected; empty local directories produce no records and the ingest command reports that there is nothing to index.
- Markdown headings identify section titles; long paragraphs split at word boundaries where possible.
- Text files use their file stem as the title unless Markdown headings provide a more specific section title.

## 6. Not included
- Adding retrieved content to the chat agent, API, or web UI.
- Changing data files or indexing order/product JSON.
- Creating Pinecone indexes or changing their schema/model.
- Running live Pinecone calls as part of tests.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| None | The index schema and configuration variable names are provided with the request. |

## 8. Change log
- v1 (2026-12-23): first version, checked against the Pinecone integration request.

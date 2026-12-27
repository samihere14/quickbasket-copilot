# Plan: Help Center Knowledge Base (Feature 4)

- Feature: 04-knowledge-base
- Spec: `specs/04-knowledge-base/spec.md`
- Rules: K1 to K8

## Architecture & Exact Contract
Following `TECH-REQUIREMENTS-PHASE-2.md` section 4 (no `langchain-community`):

1. **`copilot/knowledge.py`**
   - `load_help_pages(folder="data/help") -> list[Document]`
     - Reads all `*.md` files sorted by filename.
     - Extracts the first `# ` heading as `title` (fallback: cleaned filename).
     - Stores metadata: `{"file": filename, "title": title}`.
   - `split_pages(pages, max_chars=800) -> list[Document]`
     - Uses `MarkdownHeaderTextSplitter` on `##` headings, then `RecursiveCharacterTextSplitter(chunk_size=max_chars, chunk_overlap=100)` for any section over `max_chars`.
     - Preserves metadata: `file`, `title`, `heading`, `source = f"{title} > {heading}"`.
   - `build_index(client, embeddings, collection="quickbasket_help", folder="data/help") -> dict`
     - Loads and splits pages.
     - Computes vector size from `len(embeddings.embed_query("dimension probe"))`.
     - Deletes existing collection if present, recreates it with `VectorParams(size=dim, distance=Distance.COSINE)`.
     - Uses `QdrantVectorStore` (`langchain-qdrant`) to add all chunks.
     - Returns `{"pages": len(pages), "chunks": len(chunks)}`.
   - `HelpSearch(client, embeddings, collection="quickbasket_help", min_score=0.6)`
     - `search(query: str) -> dict`:
       - Empty/whitespace query -> `{"found": False, "results": [], "error": None}`.
       - Queries `similarity_search_with_score(query, k=3)` inside `try/except Exception`.
       - Filters/checks best score against `self.min_score`: if no results or best score `< min_score`, returns `found=False, results=[], error=None`.
       - Otherwise returns up to 3 dicts `{"text", "source", "file", "score"}` sorted best first, with `found=True, error=None`.
       - On exception -> `{"found": False, "results": [], "error": f"Help center unavailable: {exc}"}`.

2. **`copilot/cli.py`**
   - Add `rebuild-index` command:
     - Calls `get_vector_client()`, `get_embeddings()`, `build_index(...)` using `QDRANT_COLLECTION`.
     - Prints pages and chunks counts, and closes the Qdrant client cleanly.

3. **`tests/test_knowledge.py`**
   - Uses `fake_embeddings()` and `memory_qdrant()` from `tests/fakes.py` only (zero network/API calls).

## Initial Cutoff Choice
- `MIN_SCORE = 0.6` (default in `.env.example`), to be verified and tuned against `evals/help_cases.jsonl` and `evals/handover_cases.jsonl` in Feature 8.
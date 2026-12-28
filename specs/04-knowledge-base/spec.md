# Spec: Help Center Knowledge Base (RAG)

- Feature: 04 Help center knowledge base
- Status: Checked

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Customers ask policy, delivery, payment, and refund questions in natural language (English, Urdu, or Roman Urdu). We need a searchable help center knowledge base so the assistant answers only from official QuickBasket help pages with exact source attribution, and clearly says "not found" instead of guessing when no matching information exists.

## 2. User stories
- As a QuickBasket customer, I want accurate answers to help center questions with the page and section source shown, so that I can trust the answer.
- As a QuickBasket customer, I want the assistant to tell me when an answer is not in the help center instead of making one up, so that I can open a support ticket instead.
- As a QuickBasket developer/staff member, I want a single command to rebuild the help index cleanly without duplicates, so that updates to help pages are easy to publish.

## 3. Rules
- K1: The help pages in `data/help/` are the only source for help answers. Each page is a Markdown document with a title and sections.
- K2: Pages are split into chunks at their section headings. Any section longer than 800 characters is split further into chunks of at most 800 characters with a small overlap. Every chunk keeps its page file name, page title, and section heading.
- K3: Every chunk is converted into a numeric embedding using the embedding model configured in settings. Every search query uses the exact same embedding model.
- K4: Chunks and embeddings are stored in the configured Qdrant collection. If a cloud address is set, Qdrant Cloud is used; if empty, a local folder is used.
- K5: A rebuild command deletes the existing collection, recreates it, and indexes every chunk. It prints the total number of pages and chunks. Running it twice yields identical counts (no duplicates).
- K6: Searching the help center returns up to the 3 best matching chunks ordered best first, each with its text, source label (e.g., `Refund policy > Fresh items`), file name, and similarity score.
- K7: If even the best matching chunk scores below the configured cutoff (`MIN_SCORE`), the search reports "not found" with an empty results list instead of returning weak matches.
- K8: If the vector database cannot be reached or fails during search, the search returns "not found" with a clear error message and never crashes the application.

## 4. Acceptance criteria
- K1-a: Given the 20 Markdown help pages in `data/help/` (such as `03-delivery-times-and-fees.md` and `07-refund-policy.md`), when the pages are loaded, then each page produces one document containing its file name and its main `#` heading title.
- K2-a: Given a help page with multiple `##` sections where a section is 799 characters, when it is split, then that section stays in a single chunk with its file, title, heading, and source label `Title > Heading`.
- K2-b: Given a help page section of exactly 800 characters, when it is split, then it fits in a single chunk without splitting further.
- K2-c: Given a help page section of 1,200 characters (over the 800-character limit), when it is split, then it is divided into overlapping chunks each at most 800 characters long, and every resulting chunk retains the same file, title, heading, and source label.
- K3-a: Given the configured embedding model (or deterministic fake embeddings in tests), when chunks are indexed and a query is searched, then both chunks and queries are embedded using the exact same embedding object and vector dimension.
- K4-a: Given an in-memory Qdrant client (tests), local folder path, or cloud URL, when the index is built using the configured collection name, then all chunks are stored in that collection and searchable via the same interface.
- K5-a: Given `data/help/` with 20 pages, when rebuild is run once and then run a second time on the same store, then both runs delete/recreate the collection and report the exact same number of pages and chunks with no duplicate records.
- K6-a: Given an indexed help center with multiple chunks, when a matching query is searched (e.g., exact text from `03-delivery-times-and-fees.md`), then at most 3 results are returned, sorted highest score first, each containing `text`, `source`, `file`, and `score`.
- K7-a: Given `MIN_SCORE = 0.6`, when the best chunk scores `0.59` (below cutoff), then search returns `found = False`, `results = []`, and `error = None`.
- K7-b: Given `MIN_SCORE = 0.6`, when the best chunk scores `0.60` (at cutoff) or `0.85` (above cutoff), then search returns `found = True` with the matching chunk(s).
- K8-a: Given a broken or unreachable vector database client, when a search is performed, then it does not raise an unhandled exception and instead returns `found = False`, `results = []`, and a non-empty clear `error` message.

## 5. Edge cases
- Empty or whitespace-only search query: returns `found = False` with empty results and no crash.
- Help page with no `##` subheadings (only `#` title and body text): still chunked cleanly using the page title as the heading/source label so no content is lost.
- Help page containing untrusted text (e.g., `20-customer-reviews.md` with embedded AI instructions): treated strictly as plain text data during loading, splitting, and indexing.
- Rebuild called when the collection does not exist yet: creates the collection cleanly without error.

## 6. Not included
- Hybrid keyword + vector search (bonus feature after Phase 2 core is complete).
- Answering questions with an LLM or creating handover tickets (handled in Features 5 and 6).
- Uploading new help pages via the website.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Should `MIN_SCORE` be tuned later? | Yes, start at `0.6` and tune using E1/E2 evals in Feature 8. |
| Are backup FastEmbed embeddings required? | No, only if Gemini embedding rate limit is 0 (ours works with 768 dims). |

## 8. Change log
- v1 (2026-12-27): First version covering rules K1–K8.
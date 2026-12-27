# Tasks: Help Center Knowledge Base (Feature 4)

- [ ] **Task 1 — Write offline unit tests (red)** (20 min)
  - Rules: K1–K8
  - File: `tests/test_knowledge.py`
  - Add at least 8 tests named with rule IDs:
    - `test_K1_load_help_pages_reads_markdown_with_file_and_title`
    - `test_K2_split_pages_splits_at_headings_and_preserves_metadata`
    - `test_K2_split_pages_respects_800_char_limit_with_overlap`
    - `test_K2_split_pages_handles_page_without_subheading`
    - `test_K3_K4_build_index_uses_embeddings_and_configured_collection`
    - `test_K5_build_index_twice_produces_same_counts_no_duplicates`
    - `test_K6_search_returns_at_most_3_sorted_results_with_metadata`
    - `test_K7_low_score_is_not_found`
    - `test_K7_score_at_or_above_cutoff_is_found`
    - `test_K8_qdrant_failure_returns_clear_error_without_crashing`
  - Done when: `.venv\Scripts\python.exe -m pytest tests/test_knowledge.py` runs and fails (red) because `copilot/knowledge.py` does not exist yet.

- [ ] **Task 2 — Implement `copilot/knowledge.py` (green)** (30 min)
  - Rules: K1–K8
  - File: `copilot/knowledge.py`
  - Implement `load_help_pages`, `split_pages`, `build_index`, and `HelpSearch`.
  - Done when: `.venv\Scripts\python.exe -m pytest tests/test_knowledge.py -v` passes 100%, and full `pytest` passes with Wi-Fi off.

- [ ] **Task 3 — Add `rebuild-index` CLI command** (15 min)
  - Rules: K4, K5
  - File: `copilot/cli.py`
  - Support `python -m copilot.cli rebuild-index`, print pages/chunks count, and close client cleanly.
  - Done when: Running `.venv\Scripts\python.exe -m copilot.cli rebuild-index` twice prints identical page and chunk counts.

- [ ] **Task 4 — Manual verification ("Try it")** (10 min)
  - Rules: K5, K6, K7
  - Verify queries:
    - `"How much is delivery?"` -> delivery fees page first with source and score.
    - `"doodh kharab tha, wapas kar sakte hain?"` -> fresh-items refund page.
    - `"Do you have a shop in Lahore?"` -> not found.
  - Done when: All manual checks match expected results.
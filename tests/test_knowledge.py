from langchain_core.documents import Document

from copilot.knowledge import (
    HelpSearch,
    build_index,
    load_help_pages,
    split_pages,
)
from tests.fakes import fake_embeddings, memory_qdrant


def test_K1_load_help_pages_reads_markdown_with_file_and_title():
    pages = load_help_pages("data/help")
    assert len(pages) == 20
    files = {p.metadata["file"] for p in pages}
    assert "03-delivery-times-and-fees.md" in files
    assert "07-refund-policy.md" in files
    for page in pages:
        assert page.metadata["file"].endswith(".md")
        assert page.metadata["title"].strip() != ""


def test_K2_split_pages_splits_at_headings_and_preserves_metadata():
    page = Document(
        page_content=(
            "# Refund policy\n\n"
            "## Fresh items\nMilk and bread can be refunded within 1 day.\n\n"
            "## Electronics\nKettles can be refunded within 7 days."
        ),
        metadata={"file": "07-refund-policy.md", "title": "Refund policy"},
    )
    chunks = split_pages([page], max_chars=800)
    assert len(chunks) == 2
    assert chunks[0].metadata["heading"] == "Fresh items"
    assert chunks[0].metadata["source"] == "Refund policy > Fresh items"
    assert chunks[0].metadata["file"] == "07-refund-policy.md"
    assert chunks[1].metadata["heading"] == "Electronics"
    assert chunks[1].metadata["source"] == "Refund policy > Electronics"


def test_K2_split_pages_respects_800_char_limit_with_overlap():
    exact_800 = "a" * 800
    long_1200 = ("delivery fee details sentence. " * 45)[:1200]
    page = Document(
        page_content=(
            "# Delivery\n\n"
            f"## Exact\n{exact_800}\n\n"
            f"## Long\n{long_1200}"
        ),
        metadata={"file": "03-delivery.md", "title": "Delivery"},
    )
    chunks = split_pages([page], max_chars=800)
    exact_chunks = [c for c in chunks if c.metadata["heading"] == "Exact"]
    long_chunks = [c for c in chunks if c.metadata["heading"] == "Long"]

    assert len(exact_chunks) == 1
    assert len(long_chunks) >= 2
    for chunk in long_chunks:
        assert len(chunk.page_content) <= 800
        assert chunk.metadata["file"] == "03-delivery.md"
        assert chunk.metadata["title"] == "Delivery"
        assert chunk.metadata["source"] == "Delivery > Long"


def test_K2_split_pages_handles_page_without_subheading():
    page = Document(
        page_content="# About QuickBasket\n\nWe deliver groceries across Karachi.",
        metadata={"file": "01-about-quickbasket.md", "title": "About QuickBasket"},
    )
    chunks = split_pages([page], max_chars=800)
    assert len(chunks) == 1
    assert chunks[0].metadata["file"] == "01-about-quickbasket.md"
    assert chunks[0].metadata["title"] == "About QuickBasket"
    assert chunks[0].metadata["source"] == "About QuickBasket > About QuickBasket"


def test_K3_K4_build_index_uses_embeddings_and_configured_collection():
    client = memory_qdrant()
    emb = fake_embeddings()
    result = build_index(
        client=client,
        embeddings=emb,
        collection="test_help",
        folder="data/help",
    )
    assert result["pages"] == 20
    assert result["chunks"] >= 20
    names = [c.name for c in client.get_collections().collections]
    assert "test_help" in names


def test_K5_build_index_twice_produces_same_counts_no_duplicates():
    client = memory_qdrant()
    emb = fake_embeddings()
    first = build_index(
        client=client, embeddings=emb, collection="test_help", folder="data/help"
    )
    second = build_index(
        client=client, embeddings=emb, collection="test_help", folder="data/help"
    )
    assert first == second
    assert client.count(collection_name="test_help").count == second["chunks"]


def test_K6_search_returns_at_most_3_sorted_results_with_metadata(tmp_path):
    help_dir = tmp_path / "help"
    help_dir.mkdir()
    (help_dir / "01-delivery.md").write_text(
        "# Delivery\n\n## Fees\nStandard delivery costs Rs 150.\n\n"
        "## Areas\nWe deliver in Karachi.\n\n"
        "## Times\nOrders arrive in 2 hours.\n\n"
        "## Express\nExpress delivery costs Rs 300.",
        encoding="utf-8",
    )
    client = memory_qdrant()
    emb = fake_embeddings()
    build_index(client=client, embeddings=emb, collection="h", folder=str(help_dir))

    searcher = HelpSearch(client=client, embeddings=emb, collection="h", min_score=0.0)
    res = searcher.search("Standard delivery costs Rs 150.")

    assert res["found"] is True
    assert res["error"] is None
    assert 1 <= len(res["results"]) <= 3
    scores = [r["score"] for r in res["results"]]
    assert scores == sorted(scores, reverse=True)
    top = res["results"][0]
    assert set(top.keys()) == {"text", "source", "file", "score"}
    assert top["file"] == "01-delivery.md"
    assert top["source"] == "Delivery > Fees"


def test_K7_low_score_is_not_found(tmp_path):
    help_dir = tmp_path / "help"
    help_dir.mkdir()
    (help_dir / "01-delivery.md").write_text(
        "# Delivery\n\n## Fees\nStandard delivery costs Rs 150.",
        encoding="utf-8",
    )
    client = memory_qdrant()
    emb = fake_embeddings()
    build_index(client=client, embeddings=emb, collection="h", folder=str(help_dir))

    searcher = HelpSearch(client=client, embeddings=emb, collection="h", min_score=0.6)
    res = searcher.search("Completely unrelated query about Lahore branch")

    assert res["found"] is False
    assert res["results"] == []
    assert res["error"] is None


def test_K7_score_at_or_above_cutoff_is_found(tmp_path):
    help_dir = tmp_path / "help"
    help_dir.mkdir()
    (help_dir / "01-delivery.md").write_text(
        "# Delivery\n\n## Fees\nStandard delivery costs Rs 150.",
        encoding="utf-8",
    )
    client = memory_qdrant()
    emb = fake_embeddings()
    build_index(client=client, embeddings=emb, collection="h", folder=str(help_dir))

    searcher = HelpSearch(client=client, embeddings=emb, collection="h", min_score=0.6)
    res = searcher.search("Standard delivery costs Rs 150.")

    assert res["found"] is True
    assert len(res["results"]) >= 1
    assert res["results"][0]["score"] >= 0.6


def test_K8_qdrant_failure_returns_clear_error_without_crashing():
    class BrokenClient:
        def __getattr__(self, name):
            raise RuntimeError("Qdrant connection refused")

    searcher = HelpSearch(
        client=BrokenClient(),
        embeddings=fake_embeddings(),
        collection="missing",
        min_score=0.6,
    )
    res = searcher.search("How much is delivery?")
    assert res["found"] is False
    assert res["results"] == []
    assert res["error"]
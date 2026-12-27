from copilot.config import get_vector_client
from tests.fakes import fake_embeddings, memory_qdrant


def test_P4_fake_embeddings_returns_64_dims():
    emb = fake_embeddings()
    vec = emb.embed_query("delivery charges")
    assert len(vec) == 64


def test_P4_fake_embeddings_deterministic_same_text():
    emb = fake_embeddings()
    assert emb.embed_query("refund milk") == emb.embed_query("refund milk")
    assert emb.embed_query("refund milk") != emb.embed_query("delivery fee")


def test_P4_memory_qdrant_starts_empty():
    client = memory_qdrant()
    assert client.get_collections().collections == []


def test_P3_get_vector_client_uses_local_path_when_url_empty(monkeypatch, tmp_path):
    monkeypatch.setenv("QDRANT_URL", "")
    monkeypatch.setenv("QDRANT_PATH", str(tmp_path / "qdrant_local"))
    client = get_vector_client()
    assert client.get_collections().collections == []
import json

import pytest
import requests

from copilot import kb
from copilot import cli


class FakeResponse:
    def __init__(self, payload, error=None):
        self.payload = payload
        self.error = error
        self.status_code = 400 if error else 200
        self.text = error if error else json.dumps(payload)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(self.text)

    def json(self):
        return self.payload


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return self.responses.pop(0)


class FakePineconeIndex:
    def __init__(self, upsert_result=None, search_result=None):
        self.upsert_result = upsert_result or {"upsertedCount": 1}
        self.search_result = search_result or {"matches": []}
        self.upsert_calls = []
        self.search_calls = []

    def upsert_documents(self, namespace, documents):
        self.upsert_calls.append((namespace, documents))
        return self.upsert_result

    def search(self, namespace, query, top_k, fields):
        self.search_calls.append((namespace, query, top_k, fields))
        return self.search_result


def test_RAG_upsert_uses_integrated_embedding_record_fields(monkeypatch):
    fake_index = FakePineconeIndex()
    monkeypatch.setattr(kb, "_client_from_env", lambda: fake_index)
    records = [
        {
            "_id": "policy-1",
            "title": "Refunds",
            "chunk_text": "Only delivered orders can get a refund.",
        }
    ]

    result = kb.upsert_documents(records)

    assert result == {"upsertedCount": 1}
    assert fake_index.upsert_calls == [("policies", records)]


def test_RAG_upsert_sends_document_schema_fields_as_json():
    session = FakeSession([FakeResponse({"upsertedCount": 1})])
    client = kb.PineconeClient(api_key="test-key", host="index.example", session=session)
    records = [
        {"_id": "doc-1", "title": "Refunds", "chunk_text": "Refund terms."},
        {"_id": "doc-2", "title": "Delivery", "chunk_text": "Delivery terms."},
    ]

    client.upsert_documents("policies", records)

    method, url, kwargs = session.calls[0]
    assert method == "POST"
    assert url == "https://index.example/namespaces/policies/documents/upsert"
    assert kwargs["headers"]["Content-Type"] == "application/json"
    assert kwargs["headers"]["X-Pinecone-Api-Version"] == "2026-10"
    assert kwargs["headers"]["Api-Key"] == "test-key"
    assert kwargs["json"] == {"documents": records}
    assert all(set(document) == {"_id", "title", "chunk_text"} for document in kwargs["json"]["documents"])


def test_RAG_search_returns_title_text_and_score(monkeypatch):
    fake_index = FakePineconeIndex(
        search_result={
            "matches": [
                {
                    "_id": "refund-1",
                    "_score": 0.91,
                    "title": "Refunds",
                    "chunk_text": "Only delivered orders can get a refund.",
                    "unused": "not returned",
                }
            ]
        }
    )
    monkeypatch.setattr(kb, "_client_from_env", lambda: fake_index)

    results = kb.search_kb("refund delivery", top_k=2)

    assert results == [
        {
            "title": "Refunds",
            "chunk_text": "Only delivered orders can get a refund.",
            "score": 0.91,
        }
    ]
    assert fake_index.search_calls == [
        ("policies", "refund delivery", 2, ["title", "chunk_text"])
    ]


def test_RAG_search_uses_integrated_text_search_request():
    session = FakeSession(
        [
            FakeResponse(
                {
                    "matches": [
                        {
                            "_score": 0.75,
                            "title": "Support",
                            "chunk_text": "Reply in 24 hours.",
                        }
                    ]
                }
            )
        ]
    )
    client = kb.PineconeClient(api_key="test-key", host="index.example", session=session)

    response = client.search(
        namespace="policies",
        query="support reply",
        top_k=3,
        fields=["title", "chunk_text"],
    )

    method, url, kwargs = session.calls[0]
    assert method == "POST"
    assert url == "https://index.example/namespaces/policies/documents/search"
    assert kwargs["headers"]["Content-Type"] == "application/json"
    assert kwargs["json"] == {
        "top_k": 3,
        "score_by": [
            {"type": "embed", "fields": ["chunk_text"], "query": "support reply"}
        ],
        "include_fields": ["title", "chunk_text"],
    }
    assert len(response["matches"]) == 1


def test_RAG_load_documents_chunks_markdown_and_text(tmp_path):
    (tmp_path / "policies.md").write_text(
        "# QuickBasket policies\n\n## Refunds\n\nOnly delivered orders can get refunds.\n\n"
        "Day 7 is eligible; day 8 is too late.",
        encoding="utf-8",
    )
    (tmp_path / "faq.txt").write_text(
        "Support hours\n\nWe are open every day.\n\nStaff reply within 24 hours.",
        encoding="utf-8",
    )
    (tmp_path / "orders.json").write_text("not indexed", encoding="utf-8")

    docs = kb.load_documents(tmp_path, chunk_size=35)

    assert docs
    assert all(set(doc) == {"_id", "title", "chunk_text"} for doc in docs)
    assert all(len(doc["chunk_text"]) <= 35 for doc in docs)
    assert any(doc["title"] == "Refunds" for doc in docs)
    assert any(doc["title"] == "faq" for doc in docs)
    assert all("not indexed" not in doc["chunk_text"] for doc in docs)
    assert docs == kb.load_documents(tmp_path, chunk_size=35)


def test_RAG_index_host_is_used_without_control_plane_lookup(monkeypatch):
    session = FakeSession([FakeResponse({"matches": []})])
    monkeypatch.setattr(kb, "load_dotenv", lambda: None)
    monkeypatch.setattr(kb.requests, "Session", lambda: session)
    monkeypatch.setenv("PINECONE_API_KEY", "test-key")
    monkeypatch.setenv("PINECONE_HOST", "index.example")
    monkeypatch.delenv("PINECONE_INDEX", raising=False)

    kb.search_kb("query")

    assert session.calls[0][1].startswith("https://index.example/")


def test_RAG_index_name_resolves_to_host(monkeypatch):
    session = FakeSession(
        [
            FakeResponse({"host": "resolved.example"}),
            FakeResponse({"matches": []}),
        ]
    )
    monkeypatch.setattr(kb, "load_dotenv", lambda: None)
    monkeypatch.setattr(kb.requests, "Session", lambda: session)
    monkeypatch.setenv("PINECONE_API_KEY", "test-key")
    monkeypatch.delenv("PINECONE_HOST", raising=False)
    monkeypatch.setenv("PINECONE_INDEX", "quickbasket-kb")

    kb.search_kb("query")

    assert session.calls[0][0:2] == ("GET", "https://api.pinecone.io/indexes/quickbasket-kb")
    assert session.calls[0][2]["headers"]["X-Pinecone-Api-Version"] == "2026-10"
    assert session.calls[1][1].startswith("https://resolved.example/")


def test_RAG_missing_credentials_raise_clear_error(monkeypatch):
    monkeypatch.setattr(kb, "load_dotenv", lambda: None)
    monkeypatch.delenv("PINECONE_API_KEY", raising=False)
    monkeypatch.delenv("PINECONE_HOST", raising=False)
    monkeypatch.delenv("PINECONE_INDEX", raising=False)

    with pytest.raises(RuntimeError, match="PINECONE_API_KEY"):
        kb._client_from_env()


@pytest.mark.parametrize(
    ("query", "top_k"),
    [
        ("  ", 3),
        ("valid query", 0),
        ("valid query", -1),
    ],
)
def test_RAG_invalid_search_arguments_are_rejected(monkeypatch, query, top_k):
    monkeypatch.setattr(
        kb,
        "_client_from_env",
        lambda: pytest.fail("invalid inputs should not create a client"),
    )

    with pytest.raises(ValueError):
        kb.search_kb(query, top_k=top_k)


def test_RAG_http_errors_are_not_reported_as_empty_success():
    error_body = '{"error": "field chunk_text is not configured for embedding"}'
    session = FakeSession([FakeResponse({}, error=error_body)])
    client = kb.PineconeClient(api_key="test-key", host="index.example", session=session)

    with pytest.raises(
        requests.HTTPError,
        match=r'400.*\{"error": "field chunk_text is not configured for embedding"\}',
    ):
        client.search("policies", "refund", top_k=3, fields=["title", "chunk_text"])


def test_RAG_http_host_requires_tls():
    with pytest.raises(ValueError, match="HTTPS"):
        kb.PineconeClient(api_key="test-key", host="http://index.example")


def test_RAG_search_rejects_malformed_hit(monkeypatch):
    fake_index = FakePineconeIndex(
        search_result={"matches": [{"_score": 0.8, "title": "Missing text"}]}
    )
    monkeypatch.setattr(kb, "_client_from_env", lambda: fake_index)

    with pytest.raises(ValueError, match="title or chunk_text"):
        kb.search_kb("query")


def test_RAG_empty_directory_is_not_upserted(monkeypatch, tmp_path):
    monkeypatch.setattr(
        kb,
        "_client_from_env",
        lambda: pytest.fail("empty directory should not connect to Pinecone"),
    )

    assert kb.ingest_data(tmp_path) == []


def test_RAG_cli_ingest_command_dispatches(monkeypatch, capsys):
    monkeypatch.setattr(cli, "ingest_data", lambda data_dir: {"upsertedCount": 2})
    monkeypatch.setattr("sys.argv", ["copilot.cli", "kb", "ingest"])

    cli.main()

    assert json.loads(capsys.readouterr().out) == {"upsertedCount": 2}


def test_RAG_cli_search_command_dispatches(monkeypatch, capsys):
    calls = []

    def fake_search(query, top_k):
        calls.append((query, top_k))
        return [{"title": "Refunds", "chunk_text": "Terms", "score": 0.9}]

    monkeypatch.setattr(cli, "search_kb", fake_search)
    monkeypatch.setattr(
        "sys.argv",
        ["copilot.cli", "kb", "search", "refund window", "--top-k", "2"],
    )

    cli.main()

    assert calls == [("refund window", 2)]
    assert json.loads(capsys.readouterr().out)[0]["title"] == "Refunds"

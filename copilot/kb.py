import hashlib
import os
from pathlib import Path
import re
from typing import Any, Iterable
from urllib.parse import quote, urlsplit

import requests
from dotenv import load_dotenv

_PINECONE_API_VERSION = "2026-10"
_DEFAULT_INDEX = "quickbasket-kb"
_DEFAULT_NAMESPACE = "policies"
_REQUEST_TIMEOUT = 30
_MARKDOWN_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")


class PineconeClient:
    def __init__(self, api_key: str, host: str, session: requests.Session | None = None):
        if not api_key.strip():
            raise ValueError("Pinecone API key cannot be empty.")
        clean_host = host.strip().rstrip("/")
        if not clean_host:
            raise ValueError("Pinecone index host cannot be empty.")
        if "://" not in clean_host:
            clean_host = f"https://{clean_host}"
        if urlsplit(clean_host).scheme.lower() != "https":
            raise ValueError("Pinecone index host must use HTTPS.")

        self._api_key = api_key
        self._host = clean_host
        self._session = session or requests.Session()

    def _request(
        self,
        method: str,
        url: str,
        content_type: str,
        **kwargs: Any,
    ) -> dict[str, Any]:
        response = self._session.request(
            method,
            url,
            headers={
                "Api-Key": self._api_key,
                "Content-Type": content_type,
                "X-Pinecone-Api-Version": _PINECONE_API_VERSION,
            },
            timeout=_REQUEST_TIMEOUT,
            **kwargs,
        )
        if response.status_code >= 400:
            raise requests.HTTPError(
                f"Pinecone request failed with HTTP {response.status_code}: {response.text}",
                response=response,
            )
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("Pinecone returned an invalid response.")
        return payload

    def upsert_documents(
        self,
        namespace: str,
        documents: list[dict[str, str]],
    ) -> dict[str, Any]:
        encoded_namespace = quote(namespace, safe="")
        return self._request(
            "POST",
            f"{self._host}/namespaces/{encoded_namespace}/documents/upsert",
            "application/json",
            json={"documents": documents},
        )

    def search(
        self,
        namespace: str,
        query: str,
        top_k: int,
        fields: list[str],
    ) -> dict[str, Any]:
        encoded_namespace = quote(namespace, safe="")
        return self._request(
            "POST",
            f"{self._host}/namespaces/{encoded_namespace}/documents/search",
            "application/json",
            json={
                "top_k": top_k,
                "score_by": [
                    {"type": "embed", "fields": ["chunk_text"], "query": query}
                ],
                "include_fields": fields,
            },
        )


def _client_from_env() -> PineconeClient:
    load_dotenv()
    api_key = os.getenv("PINECONE_API_KEY", "").strip()
    host = os.getenv("PINECONE_HOST", "").strip()
    index_name = os.getenv("PINECONE_INDEX", _DEFAULT_INDEX).strip()

    if not api_key:
        raise RuntimeError("PINECONE_API_KEY is missing from the environment or .env.")
    if not host and not index_name:
        raise RuntimeError("Set either PINECONE_HOST or PINECONE_INDEX.")

    session = requests.Session()
    if not host:
        response = session.request(
            "GET",
            f"https://api.pinecone.io/indexes/{quote(index_name, safe='')}",
            headers={
                "Api-Key": api_key,
                "X-Pinecone-Api-Version": _PINECONE_API_VERSION,
            },
            timeout=_REQUEST_TIMEOUT,
        )
        response.raise_for_status()
        index_info = response.json()
        host = index_info.get("host", "") if isinstance(index_info, dict) else ""
        if not host:
            raise ValueError(f"Pinecone did not return a host for index '{index_name}'.")

    return PineconeClient(api_key=api_key, host=host, session=session)


def _validated_records(docs: Iterable[dict[str, Any]]) -> list[dict[str, str]]:
    records: list[dict[str, str]] = []
    for index, doc in enumerate(docs):
        if not isinstance(doc, dict):
            raise ValueError(f"Document at position {index} must be a mapping.")
        record: dict[str, str] = {}
        for field in ("_id", "title", "chunk_text"):
            value = doc.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Document at position {index} requires a non-empty '{field}'.")
            record[field] = value
        records.append(record)
    if not records:
        raise ValueError("At least one document is required for upsert.")
    return records


def upsert_documents(docs: Iterable[dict[str, Any]]) -> dict[str, Any]:
    records = _validated_records(docs)
    client = _client_from_env()
    return client.upsert_documents(_DEFAULT_NAMESPACE, records)


def search_kb(query: str, top_k: int = 3) -> list[dict[str, Any]]:
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Search query must not be empty.")
    if not isinstance(top_k, int) or isinstance(top_k, bool) or top_k < 1:
        raise ValueError("top_k must be a positive integer.")

    client = _client_from_env()
    response = client.search(
        namespace=_DEFAULT_NAMESPACE,
        query=query.strip(),
        top_k=top_k,
        fields=["title", "chunk_text"],
    )
    hits = response.get("matches")
    if not isinstance(hits, list):
        raise ValueError("Pinecone search response is missing matches.")

    matches = []
    for match in hits:
        if not isinstance(match, dict):
            raise ValueError("Pinecone search response contains a malformed hit.")
        title = match.get("title")
        chunk_text = match.get("chunk_text")
        score = match.get("_score")
        if not isinstance(title, str) or not isinstance(chunk_text, str):
            raise ValueError("Pinecone search hit is missing title or chunk_text.")
        if not isinstance(score, (int, float)) or isinstance(score, bool):
            raise ValueError("Pinecone search hit is missing a numeric score.")
        matches.append(
            {
                "title": title,
                "chunk_text": chunk_text,
                "score": score,
            }
        )
    return matches


def _split_long_paragraph(text: str, chunk_size: int) -> list[str]:
    words = text.split()
    chunks: list[str] = []
    current = ""
    for word in words:
        if len(word) > chunk_size:
            if current:
                chunks.append(current)
                current = ""
            chunks.extend(word[start : start + chunk_size] for start in range(0, len(word), chunk_size))
            continue
        candidate = f"{current} {word}".strip()
        if current and len(candidate) > chunk_size:
            chunks.append(current)
            current = word
        else:
            current = candidate
    if current:
        chunks.append(current)
    return chunks


def _chunk_paragraphs(paragraphs: list[str], chunk_size: int) -> list[str]:
    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        paragraph_chunks = _split_long_paragraph(paragraph, chunk_size)
        for paragraph_chunk in paragraph_chunks:
            candidate = f"{current}\n\n{paragraph_chunk}".strip()
            if current and len(candidate) > chunk_size:
                chunks.append(current)
                current = paragraph_chunk
            else:
                current = candidate
    if current:
        chunks.append(current)
    return chunks


def load_documents(data_dir: str | Path = "data", chunk_size: int = 1000) -> list[dict[str, str]]:
    if not isinstance(chunk_size, int) or isinstance(chunk_size, bool) or chunk_size < 1:
        raise ValueError("chunk_size must be a positive integer.")

    base = Path(data_dir)
    paths = sorted([*base.glob("*.md"), *base.glob("*.txt")])
    documents: list[dict[str, str]] = []
    for path in paths:
        sections: list[tuple[str, list[str]]] = []
        title = path.stem
        paragraphs: list[str] = []
        lines: list[str] = []

        def finish_paragraph() -> None:
            paragraph = " ".join(line.strip() for line in lines if line.strip()).strip()
            if paragraph:
                paragraphs.append(paragraph)
            lines.clear()

        def finish_section() -> None:
            finish_paragraph()
            if paragraphs:
                sections.append((title, list(paragraphs)))
                paragraphs.clear()

        for line in path.read_text(encoding="utf-8").splitlines():
            heading = _MARKDOWN_HEADING_RE.match(line) if path.suffix.lower() == ".md" else None
            if heading:
                finish_section()
                title = heading.group(1).strip()
            elif not line.strip():
                finish_paragraph()
            else:
                lines.append(line)
        finish_section()

        for section_index, (section_title, section_paragraphs) in enumerate(sections):
            chunks = _chunk_paragraphs(section_paragraphs, chunk_size)
            for chunk_index, text in enumerate(chunks):
                stable_value = f"{path.name}\0{section_index}\0{chunk_index}\0{text}"
                record_id = hashlib.sha256(stable_value.encode("utf-8")).hexdigest()[:24]
                documents.append(
                    {
                        "_id": f"kb-{record_id}",
                        "title": section_title,
                        "chunk_text": text,
                    }
                )
    return documents


def ingest_data(data_dir: str | Path = "data") -> dict[str, Any] | list[dict[str, str]]:
    documents = load_documents(data_dir)
    if not documents:
        return []
    return upsert_documents(documents)

from pathlib import Path

from langchain_core.documents import Document
from langchain_qdrant import QdrantVectorStore
from langchain_text_splitters import (
    MarkdownHeaderTextSplitter,
    RecursiveCharacterTextSplitter,
)
from qdrant_client.http.models import Distance, VectorParams


def _extract_title(text: str, fallback: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# ") and not stripped.startswith("##"):
            return stripped[2:].strip()
    return fallback


def load_help_pages(folder: str = "data/help") -> list[Document]:
    base = Path(folder)
    pages: list[Document] = []
    for path in sorted(base.glob("*.md")):
        content = path.read_text(encoding="utf-8")
        fallback_title = path.stem.replace("-", " ").title()
        title = _extract_title(content, fallback_title)
        pages.append(
            Document(
                page_content=content,
                metadata={"file": path.name, "title": title},
            )
        )
    return pages


def split_pages(pages: list[Document], max_chars: int = 800) -> list[Document]:
    header_splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=[("##", "heading")],
        strip_headers=True,
    )
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=max_chars,
        chunk_overlap=100,
    )

    chunks: list[Document] = []
    for page in pages:
        file_name = page.metadata["file"]
        title = page.metadata["title"]

        # Remove top-level # title line so it doesn't clutter section text
        body_lines = [
            line
            for line in page.page_content.splitlines()
            if not (line.strip().startswith("# ") and not line.strip().startswith("##"))
        ]
        body = "\n".join(body_lines).strip()

        sections = header_splitter.split_text(body) if body else []
        if not sections:
            sections = [Document(page_content=body, metadata={"heading": title})]

        for section in sections:
            text = section.page_content.strip()
            if not text:
                continue
            heading = (section.metadata.get("heading") or title).strip()
            source = f"{title} > {heading}"

            pieces = [text] if len(text) <= max_chars else text_splitter.split_text(text)
            for piece in pieces:
                chunks.append(
                    Document(
                        page_content=piece,
                        metadata={
                            "file": file_name,
                            "title": title,
                            "heading": heading,
                            "source": source,
                        },
                    )
                )

    return chunks


def build_index(
    client,
    embeddings,
    collection: str = "quickbasket_help",
    folder: str = "data/help",
) -> dict:
    pages = load_help_pages(folder)
    chunks = split_pages(pages)

    dim = len(embeddings.embed_query("dimension probe"))

    if client.collection_exists(collection):
        client.delete_collection(collection)

    client.create_collection(
        collection_name=collection,
        vectors_config=VectorParams(size=dim, distance=Distance.COSINE),
    )

    vector_store = QdrantVectorStore(
        client=client,
        collection_name=collection,
        embedding=embeddings,
    )
    if chunks:
        vector_store.add_documents(chunks)

    return {"pages": len(pages), "chunks": len(chunks)}


class HelpSearch:
    def __init__(
        self,
        client,
        embeddings,
        collection: str = "quickbasket_help",
        min_score: float = 0.6,
    ):
        self.client = client
        self.embeddings = embeddings
        self.collection = collection
        self.min_score = min_score

    def search(self, query: str) -> dict:
        if not query or not query.strip():
            return {"found": False, "results": [], "error": None}

        try:
            vector_store = QdrantVectorStore(
                client=self.client,
                collection_name=self.collection,
                embedding=self.embeddings,
            )
            hits = vector_store.similarity_search_with_score(query, k=3)
        except Exception as exc:
            return {
                "found": False,
                "results": [],
                "error": f"Help center unavailable: {exc}",
            }

        hits = sorted(hits, key=lambda item: float(item[1]), reverse=True)
        if not hits or float(hits[0][1]) < self.min_score:
            return {"found": False, "results": [], "error": None}

        results = [
            {
                "text": doc.page_content,
                "source": doc.metadata.get("source", ""),
                "file": doc.metadata.get("file", ""),
                "score": float(score),
            }
            for doc, score in hits
        ]
        return {"found": True, "results": results, "error": None}
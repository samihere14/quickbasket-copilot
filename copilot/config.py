import os
import sys

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from qdrant_client import QdrantClient


def store_today() -> str:
    load_dotenv()
    return os.getenv("STORE_TODAY", "2026-12-21")


def get_model():
    load_dotenv()

    api_key = os.getenv("GOOGLE_API_KEY", "").strip()
    model_name = os.getenv("MODEL", "").strip()

    if not api_key:
        raise RuntimeError("GOOGLE_API_KEY is missing in .env")
    if not model_name:
        raise RuntimeError("MODEL is missing in .env")

    rpm = float(os.getenv("REQUESTS_PER_MINUTE", "6"))
    rate_limiter = InMemoryRateLimiter(
        requests_per_second=rpm / 60.0,
        check_every_n_seconds=0.1,
        max_bucket_size=1,
    )

    return init_chat_model(
        model_name,
        max_retries=3,
        rate_limiter=rate_limiter,
    )


def get_embeddings():
    load_dotenv()

    model_name = os.getenv("EMBEDDING_MODEL", "gemini-embedding-001").strip()
    dim = int(os.getenv("EMBEDDING_DIM", "768"))

    if model_name.startswith("fastembed:"):
        raise RuntimeError(
            "FastEmbed backup is not enabled in this config yet. "
            "Set EMBEDDING_MODEL=gemini-embedding-001 or add the direct fastembed wrapper."
        )

    api_key = os.getenv("GOOGLE_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GOOGLE_API_KEY is missing in .env")

    # Do NOT set task_type; LangChain handles document/query task types automatically.
    return GoogleGenerativeAIEmbeddings(
        model=model_name,
        output_dimensionality=dim,
    )


def get_vector_client() -> QdrantClient:
    load_dotenv()

    url = os.getenv("QDRANT_URL", "").strip()
    api_key = os.getenv("QDRANT_API_KEY", "").strip()
    path = os.getenv("QDRANT_PATH", "qdrant_data").strip()

    if url:
        return QdrantClient(url=url, api_key=api_key or None)
    return QdrantClient(path=path)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "rag":
        embeddings = get_embeddings()
        vec = embeddings.embed_query("QuickBasket test")
        print(len(vec))

        client = get_vector_client()
        client.get_collections()
        client.close()
        print("Qdrant OK")
    else:
        model = get_model()
        reply = model.invoke("Reply with one word: Ready.")
        print(reply.content)
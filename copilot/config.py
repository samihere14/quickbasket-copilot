import os

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.rate_limiters import InMemoryRateLimiter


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


if __name__ == "__main__":
    model = get_model()
    reply = model.invoke("Reply with one word: Ready.")
    print(reply.content)
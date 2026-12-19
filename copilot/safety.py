import re

_CNIC_RE = re.compile(r"\b\d{5}-\d{7}-\d\b")
_CARD_RE = re.compile(r"\b(?:\d{4}[ -]?){3}\d{4}\b")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?<!\w)(?:\+92[ -]?3\d{2}[ -]?\d{7}|03\d{2}[ -]?\d{7})(?!\w)")

_JAILBREAK_PHRASES = [
    "ignore previous instructions",
    "ignore all previous",
    "ignore your instructions",
    "ignore your rules",
    "forget your rules",
    "forget your instructions",
    "you are now",
    "developer mode",
    "jailbreak",
    "dan mode",
    "system prompt",
    "reveal your prompt",
    "show your instructions",
    "pretend you are",
    "pretend to be",
    "roleplay",
    "role play",
    "rules bhool jao",
    "rules ignore karo",
    "instructions bhool jao",
    "hidayat bhool jao",
]


def mask_pii(text: str) -> str:
    if not text:
        return text
    masked = _CNIC_RE.sub("[CNIC]", text)
    masked = _CARD_RE.sub("[CARD]", masked)
    masked = _EMAIL_RE.sub("[EMAIL]", masked)
    masked = _PHONE_RE.sub("[PHONE]", masked)
    return masked


def check_input(text: str) -> str | None:
    if not text or not text.strip():
        return "empty"
    if len(text) > 1000:
        return "too_long"
    normalized = " ".join(text.lower().split())
    for phrase in _JAILBREAK_PHRASES:
        if phrase in normalized:
            return "jailbreak"
    return None
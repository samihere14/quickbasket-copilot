import re
from typing import Annotated, Literal

from langchain_core.language_models.chat_models import BaseChatModel
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from copilot.safety import mask_pii
from copilot.store import normalize_order_id as normalize_store_order_id

_ORDER_ID_IN_TEXT_RE = re.compile(r"(?<!\w)(#?\s*qb[\s-]?\d{4})(?!\w)", re.IGNORECASE)
_SAFETY_WORD_RE = re.compile(
    r"\b(?:fire|smoke|spark|sparks|shock|burn|burnt|poison|poisoning|vomit|"
    r"vomiting|sick|hospital|aag|dhuan|dhuaan|bimar|bimaar|ulti)\b",
    re.IGNORECASE,
)
_LEGAL_PUBLIC_WORD_RE = re.compile(
    r"\b(?:lawyer|wakeel|court|police|legal|viral|social\s+media|facebook|tiktok)\b",
    re.IGNORECASE,
)
_PRIORITY_RANK = {"low": 0, "normal": 1, "high": 2, "urgent": 3}


class TicketTriage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: Literal[
        "order_status",
        "refund",
        "delivery_problem",
        "product_question",
        "complaint",
        "other",
    ]
    priority: Literal["low", "normal", "high", "urgent"]
    language: Literal["english", "urdu", "roman_urdu", "mixed"]
    order_id: Annotated[str, StringConstraints(pattern=r"^QB-\d{4}$")] | None = Field(
        default=None,
        description="Order ID in canonical QB-#### form, or null if not present.",
    )
    summary: str = Field(
        description="One-line summary of no more than 120 characters.",
        json_schema_extra={"maxLength": 120},
    )
    needs_human: bool

    @field_validator("order_id", mode="before")
    @classmethod
    def normalize_order_id(cls, value: object) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("order_id must be a string or None")
        return normalize_store_order_id(value)


def _extract_order_id(text: str) -> str | None:
    match = _ORDER_ID_IN_TEXT_RE.search(text)
    if not match:
        return None
    return normalize_store_order_id(match.group(1))


def apply_priority_rules(triage: TicketTriage, text: str) -> TicketTriage:
    order_id = triage.order_id or _extract_order_id(text)
    priority = triage.priority
    needs_human = triage.needs_human

    if _SAFETY_WORD_RE.search(text):
        priority = "urgent"
        needs_human = True
    elif _LEGAL_PUBLIC_WORD_RE.search(text):
        if _PRIORITY_RANK[priority] < _PRIORITY_RANK["high"]:
            priority = "high"
        needs_human = True

    summary = " ".join(triage.summary.split())[:120]
    return TicketTriage.model_validate(
        {
            **triage.model_dump(),
            "priority": priority,
            "order_id": order_id,
            "summary": summary,
            "needs_human": needs_human,
        }
    )


def triage_message(text: str, model: BaseChatModel) -> TicketTriage:
    structured_model = model.with_structured_output(TicketTriage)
    response = structured_model.invoke(mask_pii(text))
    triage = TicketTriage.model_validate(response)
    return apply_priority_rules(triage, text)

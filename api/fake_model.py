from __future__ import annotations

import json
import re
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import ConfigDict, Field, PrivateAttr

from copilot.safety import mask_pii

# Matches the canned greeting used by api.main._default_fake_model() in fake mode.
DEFAULT_DEMO_GREETING = "Hello! I can help with QuickBasket orders, products, delivery, and refunds."

_ORDER_RE = re.compile(r"\bQB-\d{4}\b", re.IGNORECASE)
_SKU_RE = re.compile(r"\b[A-Z]{1,2}-\d{3}\b")

_REASON_HINTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("damaged", ("damaged", "damage", "broken", "spoiled", "spoil", "crushed", "rotten")),
    ("wrong_item", ("wrong item", "wrong product", "wrong sku", "incorrect item", "different item", "wrong")),
    ("missing", ("missing", "not received", "didn't receive", "did not receive", "never arrived")),
    ("expired", ("expired", "expiry", "stale", "out of date")),
    ("not_working", ("not working", "defective", "faulty")),
    ("changed_mind", ("changed my mind", "change my mind", "no longer need")),
)
_REFUND_HINTS = (
    "refund", "return", "money back", "reimburse", "compensat", "damaged", "damage",
    "broken", "spoiled", "missing", "wrong item", "wrong product", "expired",
    "not working", "changed my mind",
)
_ISSUE_HINTS = ("issue", "process", "give", "approve", "request", "want", "need", "please")


def _text_of(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(str(block.get("text", "")))
            elif isinstance(block, str):
                parts.append(block)
        return "".join(parts)
    return str(content) if content is not None else ""


def _parse_json(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return value
    return value


def _find_reason(lower: str) -> str | None:
    for reason, hints in _REASON_HINTS:
        if any(hint in lower for hint in hints):
            return reason
    return None


def _tool_call(name: str, args: dict[str, Any], call_id: str) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": args, "id": call_id, "type": "tool_call"}],
    )


def _reply_from_tool(tool_msg: ToolMessage, human_text: str, call_id: str) -> AIMessage:
    name = str(getattr(tool_msg, "name", "") or "")
    data = _parse_json(tool_msg.content)
    lower = human_text.lower()

    if name == "get_order":
        if not isinstance(data, dict) or data.get("error") or data.get("ok") is False:
            oid = (_ORDER_RE.search(human_text.upper()) or [None])[0]
            return AIMessage(content=mask_pii(f"Sorry, I couldn't find order {oid or 'that order'}."))
        oid = str(data.get("order_id", ""))
        status = str(data.get("status", "unknown"))
        parts = [f"Order {oid} is currently {status}."]
        placed = data.get("placed_on")
        delivered = data.get("delivered_on")
        area = data.get("area")
        if placed:
            delivery_part = f" and delivered on {delivered}" if delivered else ""
            area_part = f" in {area}" if area else ""
            parts.append(f"Placed on {placed}{delivery_part}{area_part}.")
        items = data.get("items") or []
        if items:
            lines = [
                f"{i.get('sku', '?')} ({i.get('name', 'item')}) x{i.get('qty', 1)} at Rs {i.get('price', 0)} each"
                for i in items
                if isinstance(i, dict)
            ]
            parts.append("Items: " + "; ".join(lines) + ".")
        if data.get("total") is not None:
            fee = data.get("delivery_fee")
            fee_part = f" (including Rs {fee} delivery fee)" if fee is not None else ""
            parts.append(f"Total: Rs {data['total']}{fee_part}.")
        # Delivery notes are untrusted data from the store: show them only in the masked inspector,
        # never echoed as instructions in the assistant reply.
        if any(h in lower for h in _REFUND_HINTS) and not _SKU_RE.search(human_text.upper()):
            parts.append("If you want a refund check, tell me the item SKU and the reason.")
        return AIMessage(content=mask_pii(" ".join(parts)))

    if name == "find_products":
        products = data if isinstance(data, list) else []
        if not products or (len(products) == 1 and isinstance(products[0], dict) and products[0].get("error")):
            return AIMessage(content="Sorry, I couldn't find any matching products.")
        lines = [
            f"{p.get('sku', '?')} {p.get('name', 'Product')}: Rs {p.get('price', 0)} "
            f"({'in stock' if p.get('in_stock') else 'out of stock'})"
            for p in products
            if isinstance(p, dict)
        ]
        return AIMessage(content=mask_pii("Here are the matching products: " + "; ".join(lines) + "."))

    if name == "check_refund":
        if isinstance(data, dict) and data.get("eligible"):
            oid = (_ORDER_RE.search(human_text.upper()) or [None])[0]
            sku = (_SKU_RE.search(human_text.upper()) or [None])[0]
            reason = _find_reason(lower)
            if oid and sku and reason and any(h in lower for h in _ISSUE_HINTS):
                return _tool_call(
                    "issue_refund",
                    {"order_id": oid, "sku": sku, "reason": reason},
                    call_id,
                )
            amount = data.get("amount", 0)
            return AIMessage(
                content=mask_pii(f"Yes, this item is eligible for a refund of Rs {amount}. I can prepare the refund slip for staff approval.")
            )
        message = data.get("message", "This item is not eligible for a refund.") if isinstance(data, dict) else "This item is not eligible for a refund."
        return AIMessage(content=mask_pii(f"That refund isn't available: {message}"))

    if name == "issue_refund":
        if isinstance(data, dict) and data.get("ok"):
            return AIMessage(
                content=mask_pii(
                    f"Refund {data.get('refund_id', 'issued')} has been issued for Rs {data.get('amount', 0)}."
                )
            )
        if "rejected by staff" in _text_of(tool_msg.content).lower():
            return AIMessage(content="The refund was not approved by staff, so no refund was issued.")
        error = data.get("error", "The refund could not be issued.") if isinstance(data, dict) else "The refund could not be issued."
        return AIMessage(content=mask_pii(f"Sorry, the refund could not be issued: {error}"))

    if name == "create_ticket":
        if isinstance(data, dict) and data.get("ok"):
            return AIMessage(content=mask_pii(f"Support ticket {data.get('ticket_id', 'opened')} has been created for follow-up."))
        return AIMessage(content="Sorry, I couldn't open a support ticket right now.")

    return AIMessage(content="I can look up orders, products, refunds, and tickets for QuickBasket. What would you like to check?")


def _demo_reply(messages: list[BaseMessage], call_id: str) -> AIMessage:
    """Deterministic, tool-backed demo replies derived from the latest staff message."""
    last_human_idx = next(
        (i for i in range(len(messages) - 1, -1, -1) if isinstance(messages[i], HumanMessage)),
        -1,
    )
    if last_human_idx < 0:
        return AIMessage(content=DEFAULT_DEMO_GREETING)

    human_text = mask_pii(_text_of(messages[last_human_idx].content))
    upper = human_text.upper()
    lower = human_text.lower()

    tool_msgs = [m for m in messages[last_human_idx + 1:] if isinstance(m, ToolMessage)]
    if tool_msgs:
        return _reply_from_tool(tool_msgs[-1], human_text, call_id)

    oid_match = _ORDER_RE.search(upper)
    sku_match = _SKU_RE.search(upper)

    if oid_match and any(h in lower for h in _REFUND_HINTS):
        oid = oid_match.group(0)
        if sku_match and (reason := _find_reason(lower)):
            return _tool_call("check_refund", {"order_id": oid, "sku": sku_match.group(0), "reason": reason}, call_id)
        return _tool_call("get_order", {"order_id": oid}, call_id)

    if oid_match:
        return _tool_call("get_order", {"order_id": oid_match.group(0)}, call_id)

    if any(h in lower for h in ("create a ticket", "open a ticket", "open a case", "escalate")):
        summary = human_text.strip().replace("\n", " ")[:200] or "Support follow-up"
        return _tool_call(
            "create_ticket",
            {"summary": summary, "category": "complaint" if "complaint" in lower else "other", "priority": "normal"},
            call_id,
        )

    if sku_match or lower.strip(" ?!.") not in ("hi", "hello", "hey", "good morning", "assalam o alaikum"):
        query = sku_match.group(0) if sku_match else re.sub(
            r"\b(what|is|are|the|price|of|do|you|have|any|in|stock|available|please|tell|me|about|product|products|check|show)\b|[?!.]",
            " ",
            lower,
        ).strip() or "milk"
        return _tool_call("find_products", {"query": query}, call_id)

    return AIMessage(content=DEFAULT_DEMO_GREETING)


class ScriptedFakeChatModel(BaseChatModel):
    """Deterministic fake model for API demo/tests (no network, no API key).

    Explicit `replies` are consumed in order by tests. When the scripted replies
    are exhausted (or only the default demo greeting is configured), the model
    generates tool-backed demo responses from the latest staff message instead of
    returning a dead-end fallback.
    """

    model_config = ConfigDict(arbitrary_types_allowed=True)

    replies: list[Any] = Field(default_factory=list)
    seen: list[list[BaseMessage]] = Field(default_factory=list)
    _idx: int = 0
    _demo_calls: int = PrivateAttr(default=0)

    @property
    def _llm_type(self) -> str:
        return "scripted-fake"

    def _is_default_demo_config(self) -> bool:
        if len(self.replies) != 1:
            return False
        item = self.replies[0]
        return isinstance(item, AIMessage) and _text_of(item.content) == DEFAULT_DEMO_GREETING

    def _next_reply(self, messages: list[BaseMessage]) -> Any:
        if self._is_default_demo_config():
            return self._demo_reply(messages)
        if self._idx >= len(self.replies):
            return self._demo_reply(messages)
        item = self.replies[self._idx]
        self._idx += 1
        return item

    def _demo_reply(self, messages: list[BaseMessage]) -> AIMessage:
        self._demo_calls += 1
        return _demo_reply(messages, f"demo_call_{self._demo_calls}")

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.seen.append(list(messages))
        item = self._next_reply(messages)
        if isinstance(item, AIMessage):
            msg = item
        elif isinstance(item, dict) and "tool_call" in item:
            name, args = item["tool_call"]
            msg = _tool_call(name, args, f"call_{self._idx}")
        else:
            msg = AIMessage(content=str(item))
        return ChatResult(generations=[ChatGeneration(message=msg)])

    def bind_tools(self, tools: Any, **kwargs: Any) -> "ScriptedFakeChatModel":
        return self

import json
from pathlib import Path
import time
from typing import Any

from langchain.agents import create_agent
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver

from copilot.logs import log_event

TOOL_NAMES = [
    "get_order",
    "find_products",
    "check_refund",
    "issue_refund",
    "create_ticket",
]


def _load_policies(policies_path: str | Path = "data/policies.md") -> str:
    path = Path(policies_path)
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    return ""


def _build_system_prompt() -> str:
    policies = _load_policies()
    return (
        "You are QuickBasket's customer support copilot in Karachi.\n\n"
        "Behavior rules:\n"
        "- Use tools for every order, product, refund, or ticket fact. Never invent data.\n"
        "- Always call check_refund before promising a refund.\n"
        "- Reply in the customer's language (English, Urdu, or Roman Urdu).\n"
        "- Talk only about QuickBasket orders, products, delivery, refunds, and policies.\n"
        "- If a problem cannot be solved directly or a tool fails, apologize politely and offer or create a ticket.\n\n"
        f"Store Policies:\n{policies}"
    )


def _get_thread_id(config: RunnableConfig | None) -> str | None:
    if not config:
        return None
    configurable = config.get("configurable", {})
    return configurable.get("thread_id")


def _run_and_log(
    log_path: str | Path,
    tool_name: str,
    args: dict[str, Any],
    config: RunnableConfig | None,
    fn,
) -> str:
    start = time.perf_counter()
    thread_id = _get_thread_id(config)
    extra = {"thread_id": thread_id} if thread_id else {}
    try:
        result = fn()
        ms = round((time.perf_counter() - start) * 1000, 2)
        log_event(
            log_path,
            "tool_call",
            level="INFO",
            tool=tool_name,
            args=args,
            ok=True,
            ms=ms,
            **extra,
        )
        return json.dumps(result, ensure_ascii=False)
    except Exception as exc:
        ms = round((time.perf_counter() - start) * 1000, 2)
        log_event(
            log_path,
            "tool_call",
            level="INFO",
            tool=tool_name,
            args=args,
            ok=False,
            ms=ms,
            **extra,
        )
        log_event(
            log_path,
            "error",
            level="ERROR",
            where=f"tool:{tool_name}",
            error=str(exc),
            **extra,
        )
        return json.dumps(
            {
                "ok": False,
                "error": "Sorry, this tool ran into a problem. Please apologize to the customer and offer to create a support ticket.",
            },
            ensure_ascii=False,
        )


def build_agent(
    model: Any,
    store: Any,
    checkpointer: Any = None,
    log_path: str | Path = "logs/copilot.jsonl",
):
    @tool
    def get_order(order_id: str, config: RunnableConfig) -> str:
        """Look up a QuickBasket order by its ID (e.g., QB-1001). Returns masked order details or 'not found'."""
        return _run_and_log(
            log_path,
            "get_order",
            {"order_id": order_id},
            config,
            lambda: store.get_order(order_id) or {"error": "not found"},
        )

    @tool
    def find_products(query: str, config: RunnableConfig) -> str:
        """Search QuickBasket products by name or SKU. Returns up to 5 matching products with price and stock status."""
        return _run_and_log(
            log_path,
            "find_products",
            {"query": query},
            config,
            lambda: store.find_products(query),
        )

    @tool
    def check_refund(order_id: str, sku: str, reason: str, config: RunnableConfig) -> str:
        """Check whether an item line in an order is eligible for a refund and calculate the refund amount."""
        return _run_and_log(
            log_path,
            "check_refund",
            {"order_id": order_id, "sku": sku, "reason": reason},
            config,
            lambda: store.check_refund(order_id, sku, reason),
        )

    @tool
    def issue_refund(order_id: str, sku: str, reason: str, config: RunnableConfig) -> str:
        """Issue a refund for one item line in an order. Re-checks all refund rules and returns a refund ID or error."""
        return _run_and_log(
            log_path,
            "issue_refund",
            {"order_id": order_id, "sku": sku, "reason": reason},
            config,
            lambda: store.issue_refund(order_id, sku, reason),
        )

    @tool
    def create_ticket(
        summary: str,
        category: str,
        priority: str,
        order_id: str | None = None,
        config: RunnableConfig = None,
    ) -> str:
        """Create a support ticket for staff follow-up with summary (1-200 chars), category, priority, and optional order_id."""
        args = {
            "summary": summary,
            "category": category,
            "priority": priority,
            "order_id": order_id,
        }
        return _run_and_log(
            log_path,
            "create_ticket",
            args,
            config,
            lambda: store.create_ticket(summary, category, priority, order_id=order_id),
        )

    tools = [get_order, find_products, check_refund, issue_refund, create_ticket]
    saver = checkpointer if checkpointer is not None else InMemorySaver()

    return create_agent(
        model=model,
        tools=tools,
        system_prompt=_build_system_prompt(),
        checkpointer=saver,
    )
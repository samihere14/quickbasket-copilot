from datetime import date
import json
from pathlib import Path
import re
import sqlite3

from copilot.config import store_today
from copilot.safety import mask_pii

_ORDER_ID_RE = re.compile(r"^#?\s*qb[\s-]?(\d{4})$", re.IGNORECASE)

VALID_REASONS = {
    "damaged",
    "wrong_item",
    "missing",
    "expired",
    "not_working",
    "changed_mind",
}

REASON_CATEGORIES = {
    "damaged": {"fresh", "grocery", "household", "electronics"},
    "wrong_item": {"fresh", "grocery", "household", "electronics"},
    "missing": {"fresh", "grocery", "household", "electronics"},
    "expired": {"fresh", "grocery"},
    "not_working": {"electronics"},
    "changed_mind": {"grocery", "household"},
}

VALID_CATEGORIES = {
    "order_status",
    "refund",
    "delivery_problem",
    "product_question",
    "complaint",
    "other",
}

VALID_PRIORITIES = {"low", "normal", "high", "urgent"}


def normalize_order_id(text: str) -> str | None:
    if not isinstance(text, str):
        return None
    match = _ORDER_ID_RE.match(text.strip())
    if not match:
        return None
    return f"QB-{match.group(1)}"


def _mask_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) < 6:
        return "[PHONE]"
    return f"{digits[:4]}-*****{digits[-2:]}"


def _normalize_reason(reason: str) -> str:
    if not isinstance(reason, str):
        return ""
    return re.sub(r"[\s-]+", "_", reason.strip().lower())


class Store:
    def __init__(
        self,
        data_dir: str | Path = "data",
        today: str | None = None,
        db_path: str | Path | None = None,
    ):
        base = Path(data_dir)
        self._today = date.fromisoformat(today or store_today())

        raw_products = json.loads((base / "products.json").read_text(encoding="utf-8"))
        self._products = list(raw_products)
        self._products_by_sku = {p["sku"].upper(): p for p in self._products}

        raw_orders = json.loads((base / "orders.json").read_text(encoding="utf-8"))
        self._orders = {o["order_id"].upper(): o for o in raw_orders}

        self._refunds: list[dict] = []
        self._refunded_lines: set[tuple[str, str]] = set()
        self._tickets: list[dict] = []

        self._conn: sqlite3.Connection | None = None
        if db_path is not None:
            db_str = str(db_path)
            if db_str != ":memory:":
                Path(db_str).parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(db_str, check_same_thread=False)
            self._conn.row_factory = sqlite3.Row
            self._init_db()
            self._load_from_db()

    def _init_db(self) -> None:
        assert self._conn is not None
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS store_refunds (
                refund_id TEXT PRIMARY KEY,
                order_id TEXT NOT NULL,
                sku TEXT NOT NULL,
                reason TEXT NOT NULL,
                amount INTEGER NOT NULL
            )
            """
        )
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS store_tickets (
                ticket_id TEXT PRIMARY KEY,
                summary TEXT NOT NULL,
                category TEXT NOT NULL,
                priority TEXT NOT NULL,
                order_id TEXT
            )
            """
        )
        self._conn.commit()

    def _load_from_db(self) -> None:
        assert self._conn is not None
        refund_rows = self._conn.execute(
            "SELECT refund_id, order_id, sku, reason, amount FROM store_refunds ORDER BY rowid ASC"
        ).fetchall()
        for r in refund_rows:
            item = {
                "refund_id": r["refund_id"],
                "order_id": r["order_id"],
                "sku": r["sku"],
                "reason": r["reason"],
                "amount": r["amount"],
            }
            self._refunds.append(item)
            self._refunded_lines.add((item["order_id"].upper(), item["sku"].upper()))

        ticket_rows = self._conn.execute(
            "SELECT ticket_id, summary, category, priority, order_id FROM store_tickets ORDER BY rowid ASC"
        ).fetchall()
        for t in ticket_rows:
            self._tickets.append(
                {
                    "ticket_id": t["ticket_id"],
                    "summary": t["summary"],
                    "category": t["category"],
                    "priority": t["priority"],
                    "order_id": t["order_id"],
                }
            )

    def get_order(self, order_id: str) -> dict | None:
        norm_id = normalize_order_id(order_id)
        if not norm_id or norm_id not in self._orders:
            return None
        raw = self._orders[norm_id]
        items = []
        for item in raw["items"]:
            sku_upper = item["sku"].upper()
            product = self._products_by_sku.get(sku_upper, {})
            qty = item["qty"]
            price = item["price"]
            items.append(
                {
                    "sku": item["sku"],
                    "name": product.get("name", item["sku"]),
                    "category": product.get("category", "unknown"),
                    "qty": qty,
                    "price": price,
                    "line_total": qty * price,
                }
            )
        return {
            "order_id": raw["order_id"],
            "customer_name": raw["customer_name"],
            "phone": _mask_phone(raw["phone"]),
            "area": raw["area"],
            "note": mask_pii(raw.get("note", "")),
            "status": raw["status"],
            "placed_on": raw["placed_on"],
            "delivered_on": raw.get("delivered_on"),
            "items": items,
            "delivery_fee": raw["delivery_fee"],
            "total": raw["total"],
        }

    def find_products(self, query: str) -> list[dict]:
        q = (query or "").strip().lower()
        if not q:
            return []
        matches = [
            {
                "sku": p["sku"],
                "name": p["name"],
                "category": p["category"],
                "price": p["price"],
                "in_stock": p["in_stock"],
            }
            for p in self._products
            if q in p["name"].lower() or q in p["sku"].lower()
        ]
        return matches[:5]

    def check_refund(self, order_id: str, sku: str, reason: str) -> dict:
        norm_id = normalize_order_id(order_id)
        if not norm_id or norm_id not in self._orders:
            return {"eligible": False, "amount": 0, "message": "Order not found."}

        raw_order = self._orders[norm_id]
        if raw_order["status"].lower() != "delivered":
            return {"eligible": False, "amount": 0, "message": "Only delivered orders can be refunded."}

        sku_upper = (sku or "").strip().upper()
        item = next((i for i in raw_order["items"] if i["sku"].upper() == sku_upper), None)
        if not item:
            return {"eligible": False, "amount": 0, "message": "Item SKU not found in this order."}

        norm_reason = _normalize_reason(reason)
        if norm_reason not in VALID_REASONS:
            return {"eligible": False, "amount": 0, "message": f"Invalid refund reason: {reason}."}

        product = self._products_by_sku.get(item["sku"].upper(), {})
        category = product.get("category", "").lower()
        if category not in REASON_CATEGORIES[norm_reason]:
            return {
                "eligible": False,
                "amount": 0,
                "message": f"Reason '{norm_reason}' is not allowed for category '{category}'.",
            }

        delivered_on = raw_order.get("delivered_on")
        if not delivered_on:
            return {"eligible": False, "amount": 0, "message": "Delivery date is missing."}
        days_since = (self._today - date.fromisoformat(delivered_on)).days
        max_days = 1 if category == "fresh" else 7
        if days_since < 0 or days_since > max_days:
            return {
                "eligible": False,
                "amount": 0,
                "message": f"Refund window expired ({days_since} days since delivery; limit is {max_days} day(s)).",
            }

        if (norm_id, item["sku"].upper()) in self._refunded_lines:
            return {"eligible": False, "amount": 0, "message": "This item line has already been refunded."}

        amount = item["qty"] * item["price"]
        return {"eligible": True, "amount": amount, "message": f"Eligible for refund of Rs. {amount}."}

    def issue_refund(self, order_id: str, sku: str, reason: str) -> dict:
        check = self.check_refund(order_id, sku, reason)
        if not check["eligible"]:
            return {"ok": False, "error": check["message"]}

        norm_id = normalize_order_id(order_id)
        raw_order = self._orders[norm_id]
        sku_upper = sku.strip().upper()
        matched_sku = next(i["sku"] for i in raw_order["items"] if i["sku"].upper() == sku_upper)
        norm_reason = _normalize_reason(reason)

        refund_id = f"RF-{len(self._refunds) + 1:04d}"
        record = {
            "refund_id": refund_id,
            "order_id": norm_id,
            "sku": matched_sku,
            "reason": norm_reason,
            "amount": check["amount"],
        }
        self._refunded_lines.add((norm_id, matched_sku.upper()))
        self._refunds.append(record)

        if self._conn is not None:
            self._conn.execute(
                "INSERT INTO store_refunds (refund_id, order_id, sku, reason, amount) VALUES (?, ?, ?, ?, ?)",
                (refund_id, norm_id, matched_sku, norm_reason, check["amount"]),
            )
            self._conn.commit()

        return {"ok": True, "refund_id": refund_id, "amount": check["amount"]}

    def create_ticket(
        self,
        summary: str,
        category: str,
        priority: str,
        order_id: str | None = None,
    ) -> dict:
        clean_summary = (summary or "").strip()
        if not (1 <= len(clean_summary) <= 200):
            return {"ok": False, "error": "Summary must be between 1 and 200 characters."}

        cat = (category or "").strip().lower()
        if cat not in VALID_CATEGORIES:
            return {"ok": False, "error": f"Invalid category: {category}."}

        prio = (priority or "").strip().lower()
        if prio not in VALID_PRIORITIES:
            return {"ok": False, "error": f"Invalid priority: {priority}."}

        norm_order_id = None
        if order_id is not None and str(order_id).strip() != "":
            norm_order_id = normalize_order_id(str(order_id))
            if not norm_order_id or norm_order_id not in self._orders:
                return {"ok": False, "error": "Order ID not found."}

        ticket_id = f"T-{len(self._tickets) + 1:04d}"
        record = {
            "ticket_id": ticket_id,
            "summary": clean_summary,
            "category": cat,
            "priority": prio,
            "order_id": norm_order_id,
        }
        self._tickets.append(record)

        if self._conn is not None:
            self._conn.execute(
                "INSERT INTO store_tickets (ticket_id, summary, category, priority, order_id) VALUES (?, ?, ?, ?, ?)",
                (ticket_id, clean_summary, cat, prio, norm_order_id),
            )
            self._conn.commit()

        return {"ok": True, "ticket_id": ticket_id}

    def list_tickets(self) -> list[dict]:
        return [dict(t) for t in self._tickets]

    def list_refunds(self) -> list[dict]:
        return [dict(r) for r in self._refunds]
from pathlib import Path

from copilot.store import Store
from copilot.tickets import (
    MOVES,
    REASONS,
    STATUSES,
    TicketDesk,
    approve_refund_ticket,
    detect_handover,
    reject_refund_ticket,
)


def test_T1_T2_create_and_get_ticket_persisted_in_sqlite(tmp_path: Path):
    db_file = tmp_path / "quickbasket.db"
    desk = TicketDesk(db_path=str(db_file))
    res = desk.create(
        customer_id="C-101",
        reason="not_found",
        summary="Asked about Lahore store location",
        category="other",
        chat_summary="User phone 0300-1234567 asked about Lahore.",
    )

    assert res["ok"] is True
    assert res["ticket_id"] == "T-0001"
    assert res["status"] == "open"
    assert res["existing"] is False

    # Re-open SQLite file to verify persistence
    desk2 = TicketDesk(db_path=str(db_file))
    ticket = desk2.get("T-0001")
    assert ticket is not None
    assert ticket["customer_id"] == "C-101"
    assert ticket["reason"] == "not_found"
    assert ticket["priority"] == "normal"
    assert ticket["status"] == "open"
    assert "0300-1234567" not in ticket["chat_summary"]


def test_T3_status_moves_enforced():
    assert "open" in STATUSES and "closed" in STATUSES
    assert MOVES["closed"] == set() or list(MOVES["closed"]) == []

    desk = TicketDesk(":memory:")
    tid = desk.create("C-101", "not_found", "Help needed")["ticket_id"]

    # Invalid jump from open -> closed
    bad = desk.set_status(tid, "closed")
    assert bad["ok"] is False

    # Valid moves: open -> in_progress -> resolved -> closed
    assert desk.set_status(tid, "in_progress")["ok"] is True
    assert desk.set_status(tid, "resolved")["ok"] is True
    assert desk.set_status(tid, "closed")["ok"] is True

    # Closed is final
    assert desk.set_status(tid, "open")["ok"] is False


def test_T4_T5_detect_handover_order_and_phrases():
    assert detect_handover("The kettle gave a shock and smoke came out") == "safety"
    assert detect_handover("I will call my lawyer and post this on Facebook") == "legal"
    assert detect_handover("I want to talk to a real person") == "asked_for_human"
    assert detect_handover("Mujhe kisi banday se baat karni hai") == "asked_for_human"
    # Precedence: safety > legal > asked_for_human
    assert detect_handover("Smoke came out, call my lawyer and a manager") == "safety"
    assert detect_handover("Where is my order QB-1001?") is None


def test_T6_priority_keeps_higher_of_reason_and_given():
    assert REASONS["safety"] == "urgent"
    assert REASONS["legal"] == "high"
    assert REASONS["refund_review"] == "high"
    assert REASONS["not_found"] == "normal"

    desk = TicketDesk(":memory:")
    t1 = desk.create("C-101", "safety", "Kettle sparked", priority="low")
    assert desk.get(t1["ticket_id"])["priority"] == "urgent"

    t2 = desk.create("C-101", "not_found", "Urgent question", priority="high")
    assert desk.get(t2["ticket_id"])["priority"] == "high"


def test_T7_duplicate_open_ticket_returns_existing_and_adds_note():
    desk = TicketDesk(":memory:")
    first = desk.create("C-103", "asked_for_human", "Want to talk to staff")
    second = desk.create("C-103", "asked_for_human", "Asking again for human")

    assert first["existing"] is False
    assert second["existing"] is True
    assert second["ticket_id"] == first["ticket_id"]

    ticket = desk.get(first["ticket_id"])
    assert "Asking again for human" in ticket["internal_note"]


def test_T7_duplicate_checked_by_customer_and_order_id():
    desk = TicketDesk(":memory:")
    first = desk.create("C-103", "refund_review", "Kettle refund", order_id="QB-1003")
    second = desk.create("C-103", "not_found", "Follow-up on QB-1003", order_id="QB-1003")
    other = desk.create("C-103", "not_found", "Issue with QB-1005", order_id="QB-1005")

    assert second["existing"] is True
    assert second["ticket_id"] == first["ticket_id"]
    assert other["existing"] is False
    assert other["ticket_id"] != first["ticket_id"]


def test_T10_for_customer_hides_internal_notes_and_other_customers():
    desk = TicketDesk(":memory:")
    t1 = desk.create("C-101", "not_found", "C-101 issue")["ticket_id"]
    desk.add_note(t1, "Secret staff note")
    desk.create("C-103", "not_found", "C-103 issue")

    c101_tickets = desk.for_customer("C-101")
    assert len(c101_tickets) == 1
    assert set(c101_tickets[0].keys()) == {
        "ticket_id",
        "status",
        "summary",
        "order_id",
        "staff_reply",
    }
    assert "internal_note" not in c101_tickets[0]


def test_T11_open_tickets_sorted_urgent_first_then_oldest_first():
    desk = TicketDesk(":memory:")
    t_normal = desk.create("C-101", "not_found", "Normal issue")["ticket_id"]
    t_high = desk.create("C-102", "legal", "Legal issue")["ticket_id"]
    t_urgent = desk.create("C-103", "safety", "Safety issue")["ticket_id"]
    t_closed = desk.create("C-104", "not_found", "Resolved issue")["ticket_id"]
    desk.set_status(t_closed, "resolved")

    ids = [t["ticket_id"] for t in desk.open_tickets()]
    assert ids == [t_urgent, t_high, t_normal]


def test_T11_reply_sets_waiting_on_customer():
    desk = TicketDesk(":memory:")
    tid = desk.create("C-101", "asked_for_human", "Need help")["ticket_id"]
    res = desk.reply(tid, "Your rider is on the way")

    assert res["ok"] is True
    ticket = desk.get(tid)
    assert ticket["staff_reply"] == "Your rider is on the way"
    assert ticket["status"] == "waiting_on_customer"


def test_T11_approve_refund_ticket_pays_and_resolves():
    desk = TicketDesk(":memory:")
    store = Store(data_dir="data", today="2026-12-21")
    order = store.get_order("QB-1001")
    sku = order["items"][0]["sku"]

    created = desk.create(
        customer_id="C-101",
        reason="refund_review",
        summary="Refund review for QB-1001",
        order_id="QB-1001",
        refund={"sku": sku, "amount": order["items"][0]["price"], "refund_reason": "expired"},
    )
    tid = created["ticket_id"]

    res = approve_refund_ticket(desk, store, tid)
    assert res["ok"] is True
    assert "refund_id" in res
    assert desk.get(tid)["status"] == "resolved"


def test_T11_reject_refund_ticket_saves_reason_and_resolves():
    desk = TicketDesk(":memory:")
    created = desk.create(
        customer_id="C-103",
        reason="refund_review",
        summary="Kettle refund",
        order_id="QB-1003",
        refund={"sku": "KTL-01", "amount": 6500, "refund_reason": "damaged"},
    )
    tid = created["ticket_id"]

    res = reject_refund_ticket(desk, tid, "Outside return window")
    assert res["ok"] is True
    ticket = desk.get(tid)
    assert ticket["status"] == "resolved"
    assert "Outside return window" in ticket["staff_reply"]


def test_X3_store_db_path_persists_refund_across_restart(tmp_path: Path):
    db_file = tmp_path / "store.db"
    store1 = Store(data_dir="data", today="2026-12-21", db_path=str(db_file))
    order = store1.get_order("QB-1001")
    sku = order["items"][0]["sku"]

    first = store1.issue_refund("QB-1001", sku, "expired")
    assert first["ok"] is True

    # New Store instance reading same SQLite db_path must refuse duplicate refund
    store2 = Store(data_dir="data", today="2026-12-21", db_path=str(db_file))
    second = store2.issue_refund("QB-1001", sku, "expired")
    assert second["ok"] is False
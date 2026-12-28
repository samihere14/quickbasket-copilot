# Plan: Feature 1 — Store tools and privacy

## Files to Create
1. `copilot/safety.py`
   - `mask_pii(text: str) -> str`
   - `check_input(text: str) -> str | None`
   - Regex patterns ordered carefully so CNIC/CARD/PHONE/EMAIL do not collide with order IDs or prices.
2. `copilot/store.py`
   - `normalize_order_id(text: str) -> str | None`
   - `Store(data_dir="data", today=None)`
   - Methods: `get_order`, `find_products`, `check_refund`, `issue_refund`, `create_ticket`, `list_tickets`, `list_refunds`
   - Helper `_mask_phone(phone)` for R3 (`0300-*****67` format).
   - No AI imports, no global state.
3. `tests/test_store.py`
   - At least 18 tests named after rule/AC IDs (e.g., `test_R11b_day_8_is_too_late`), using real `data/` files and explicit `today="2026-12-21"` (never calling the API).

## Design Decisions
- Order ID normalization runs before lookup in `get_order`, `check_refund`, `issue_refund`, and `create_ticket`.
- `issue_refund` calls `check_refund` internally so all money rules are enforced in code (R14 / G10).
- Refunded lines are tracked as a set of `(order_id, sku)` tuples inside each `Store` instance.
- `mask_pii` runs CNIC and CARD before PHONE where overlap could occur, and strictly checks Pakistan mobile prefixes (`03` or `+92 3`).
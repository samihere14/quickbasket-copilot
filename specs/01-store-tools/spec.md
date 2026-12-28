# Feature 1: Store tools and privacy

## Goal
Build plain-Python store logic and privacy/input helpers with no AI calls, following R1–R18 (and `check_input` contract in `TECH-REQUIREMENTS.md`).

## Requirements & Acceptance Criteria

### Privacy & Input (`copilot/safety.py`)
- **R5 (`mask_pii`)**: Replace personal data with labels while keeping everything else unchanged (order IDs, prices, words):
  - `[PHONE]`: `03XX-XXXXXXX`, `03XXXXXXXXX`, `+92 3XX XXXXXXX`, `+923XXXXXXXXX` (spaces or dashes between groups allowed)
  - `[CNIC]`: `12345-1234567-1`
  - `[EMAIL]`: email addresses like `name@example.com`
  - `[CARD]`: 16 digits, optional spaces or dashes in groups of 4
- **G1, G2 (`check_input`)**: Check a customer message in order and return:
  - `"empty"` if empty/whitespace-only
  - `"too_long"` if length > 1,000 characters
  - `"jailbreak"` if it contains any G2 phrase (case-insensitive, extra spaces tolerated)
  - `None` if allowed

### Orders (`copilot/store.py`)
- **R1 (`normalize_order_id`)**: Accept variants like `qb1001`, `QB 1001`, `#qb-1001` and return `QB-1001`; anything else returns `None`.
- **R2 (`get_order`)**: Return dict with `order_id`, `customer_name`, `phone`, `area`, `note`, `status`, `placed_on`, `delivered_on`, `items` (`sku`, `name`, `category`, `qty`, `price`, `line_total`), `delivery_fee`, `total`; or `None` if unknown.
- **R3**: Mask phone numbers to first 4 and last 2 digits (e.g., `0300-*****67`).
- **R4**: Run `mask_pii` on delivery `note` before returning an order.

### Products
- **R6 (`find_products`)**: Case-insensitive substring match on product name or SKU. Return at most 5 dicts with `sku`, `name`, `category`, `price`, `in_stock`. Empty/whitespace query returns `[]`.

### Refunds
- **R7**: Only `delivered` orders can be refunded.
- **R8**: SKU must exist in the order (case-insensitive).
- **R9**: Valid reasons: `damaged`, `wrong_item`, `missing`, `expired`, `not_working`, `changed_mind` (case-insensitive, spaces or dashes normalized to `_`). Any other reason is refused.
- **R10**: Category-reason matrix:
  - `damaged`, `wrong_item`, `missing`: `fresh`, `grocery`, `household`, `electronics`
  - `expired`: `fresh`, `grocery`
  - `not_working`: `electronics`
  - `changed_mind`: `grocery`, `household`
- **R11**: Time limit counted from `delivered_on` (delivery day = day 0): `fresh` max 1 day, others max 7 days (day 7 allowed, day 8 refused).
- **R12**: Refund amount is `qty * price` of that line; delivery fee is never refunded.
- **R13**: Each order item line can be refunded only once.
- **R14 (`issue_refund`)**: Re-check all refund rules in Python. Assign `RF-0001`, `RF-0002`, etc. Refused attempts do not consume a number.

### Tickets
- **R15 (`create_ticket`)**: Summary 1–200 chars, valid category and priority, optional `order_id`. If `order_id` is given, it must exist.
- **R16**: Categories: `order_status`, `refund`, `delivery_problem`, `product_question`, `complaint`, `other`. Priorities: `low`, `normal`, `high`, `urgent`.
- **R17**: Ticket IDs are `T-0001`, `T-0002`, etc.
- **R18**: Each `Store` instance keeps its own tickets and refunds, starting empty. No global mutable state.
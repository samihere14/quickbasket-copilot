# Plan: Bonus ticket triage

- Spec: specs/04-ticket-triage/spec.md

## 1. Approach
Define the structured response in `copilot/triage.py` using Pydantic and the R16
category/priority values. Call the passed model's structured-output wrapper once,
mask PII before model input, and apply order-ID and escalation rules in Python.
Expose the feature through a `triage` CLI subcommand that prints JSON. Cover the
rules with the existing fake model and offline unit tests.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `specs/04-ticket-triage/spec.md` | New | Records R19–R23 and acceptance criteria |
| `specs/04-ticket-triage/plan.md` | New | Records implementation approach and tests |
| `specs/04-ticket-triage/tasks.md` | New | Tracks implementation steps |
| `copilot/triage.py` | New | Defines schema and Python triage rules |
| `copilot/cli.py` | Changed | Adds the standalone `triage` command |
| `tests/test_triage.py` | New | Tests R19–R23 offline with `FakeChatModel` |

## 3. Data
The result is a `TicketTriage` object with category, priority, language,
order_id, summary, and needs_human fields. Example:
`{"category":"refund","priority":"high","language":"english","order_id":"QB-1001","summary":"Refund request","needs_human":true}`

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `apply_priority_rules` | `TicketTriage`, message text | New `TicketTriage` | R20–R23 |
| `triage_message` | Message text, passed chat model | `TicketTriage` | R19–R23 |
| `run_triage` | Message text | Prints structured JSON | CLI entry point |

## 5. Screens
`python -m copilot.cli triage "message"` prints a JSON object with the six
structured fields.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_R19_structured_output_has_all_fields` | R19 | `tests/test_triage.py` |
| `test_R20_missing_order_id_is_extracted_and_normalized` | R20 | `tests/test_triage.py` |
| `test_R21_safety_word_forces_urgent_and_human` | R21 | `tests/test_triage.py` |
| `test_R21_safety_word_requires_whole_word_match` | R21 | `tests/test_triage.py` |
| `test_R22_legal_or_public_term_forces_at_least_high` | R22 | `tests/test_triage.py` |
| `test_R23_summary_is_single_line_and_truncated` | R23 | `tests/test_triage.py` |

## 7. Risks
- The structured model could omit an order ID; a Python regex fallback recovers it from supported message forms.
- Escalation checks must use whole-word matches so ordinary substrings do not trigger false positives.

import pytest

from copilot.triage import TicketTriage, apply_priority_rules, triage_message
from tests.fakes import FakeChatModel


def _triage(**updates) -> TicketTriage:
    values = {
        "category": "other",
        "priority": "low",
        "language": "english",
        "order_id": None,
        "summary": "Customer needs help",
        "needs_human": False,
    }
    values.update(updates)
    return TicketTriage(**values)


def test_R19_structured_output_has_all_fields():
    model = FakeChatModel(
        replies=[
            {
                "category": "refund",
                "priority": "normal",
                "language": "roman_urdu",
                "order_id": None,
                "summary": "Customer requests a refund",
                "needs_human": False,
            }
        ]
    )

    result = triage_message("Mera paisa wapas chahiye. My number is 0300-1234567.", model)

    assert isinstance(result, TicketTriage)
    assert set(result.model_dump()) == {
        "category",
        "priority",
        "language",
        "order_id",
        "summary",
        "needs_human",
    }
    assert result.category == "refund"
    assert result.language == "roman_urdu"
    assert len(model.seen) == 1
    model_input = model.seen[0][0]
    assert "[PHONE]" in model_input
    assert "0300-1234567" not in model_input


def test_R19_schema_declares_summary_length_limit():
    schema = TicketTriage.model_json_schema()

    assert schema["properties"]["summary"]["maxLength"] == 120


def test_R19_schema_rejects_values_outside_R16_and_language_choices():
    with pytest.raises(ValueError):
        _triage(category="billing")
    with pytest.raises(ValueError):
        _triage(priority="critical")
    with pytest.raises(ValueError):
        _triage(language="arabic")


@pytest.mark.parametrize("order_id", ["qb1001", "QB 1001", "#qb-1001"])
def test_R20_missing_order_id_is_extracted_and_normalized(order_id):
    model = FakeChatModel(
        replies=[
            {
                "category": "order_status",
                "priority": "normal",
                "language": "english",
                "order_id": None,
                "summary": "Customer asks about delivery",
                "needs_human": False,
            }
        ]
    )

    result = triage_message(f"Where is {order_id}?", model)

    assert result.order_id == "QB-1001"


def test_R20_invalid_or_absent_order_id_returns_none():
    model = FakeChatModel(
        replies=[
            {
                "category": "other",
                "priority": "low",
                "language": "english",
                "order_id": "QB-10010",
                "summary": "Customer needs help",
                "needs_human": False,
            }
        ]
    )

    result = triage_message("Please check QB-ABCD.", model)

    assert result.order_id is None


def test_R20_model_order_id_is_normalized():
    model = FakeChatModel(
        replies=[
            {
                "category": "order_status",
                "priority": "normal",
                "language": "english",
                "order_id": "qb 1001",
                "summary": "Customer asks about delivery",
                "needs_human": False,
            }
        ]
    )

    result = triage_message("Where is my delivery?", model)

    assert result.order_id == "QB-1001"


@pytest.mark.parametrize(
    "word",
    [
        "fire",
        "smoke",
        "spark",
        "sparks",
        "shock",
        "burn",
        "burnt",
        "poison",
        "poisoning",
        "vomit",
        "vomiting",
        "sick",
        "hospital",
        "aag",
        "dhuan",
        "dhuaan",
        "bimar",
        "bimaar",
        "ulti",
    ],
)
def test_R21_safety_word_forces_urgent_and_human(word):
    result = apply_priority_rules(_triage(), f"The customer says {word.upper()}!")

    assert result.priority == "urgent"
    assert result.needs_human is True


def test_R21_safety_word_requires_whole_word_match():
    result = apply_priority_rules(_triage(), "The firefighter is sickening.")

    assert result.priority == "low"
    assert result.needs_human is False


@pytest.mark.parametrize(
    "message",
    [
        "I will call a lawyer",
        "I am taking this to court",
        "This will go viral on social media",
        "I will post this on FACEBOOK",
        "I will contact the police",
        "This is a legal complaint",
        "I will post it on TikTok",
        "Please ask wakeel to call me",
    ],
)
def test_R22_legal_or_public_term_forces_at_least_high(message):
    result = apply_priority_rules(_triage(priority="normal"), message)

    assert result.priority in {"high", "urgent"}
    assert result.needs_human is True


def test_R22_legal_term_does_not_lower_urgent_priority():
    result = apply_priority_rules(_triage(priority="urgent"), "I will call a lawyer.")

    assert result.priority == "urgent"
    assert result.needs_human is True


def test_R21_safety_term_takes_precedence_over_legal_public_term():
    result = apply_priority_rules(_triage(priority="normal"), "There is smoke; I will call a lawyer.")

    assert result.priority == "urgent"
    assert result.needs_human is True


def test_R22_legal_term_requires_whole_word_match():
    result = apply_priority_rules(_triage(), "This product has gone viralish.")

    assert result.priority == "low"
    assert result.needs_human is False


def test_R23_summary_is_single_line_and_truncated():
    result = apply_priority_rules(_triage(summary=f"{'x' * 118}\n\t more details"), "")

    assert len(result.summary) == 120
    assert "\n" not in result.summary
    assert "\t" not in result.summary


def test_R23_summary_collapses_whitespace_to_one_line():
    result = apply_priority_rules(_triage(summary="  First \t line\n second   line  "), "")

    assert result.summary == "First line second line"

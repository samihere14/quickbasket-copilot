import json

from copilot.logs import log_event, read_last_logs, summarize_logs


def test_L1_L2_L4_log_event_masks_pii_and_truncates(tmp_path):
    log_path = tmp_path / "logs" / "copilot.jsonl"
    long_text = "Call 0300-1234567 " + ("a" * 600)
    entry = log_event(
        log_path,
        "message_in",
        level="INFO",
        thread_id="t-1",
        text=long_text,
        meta={"email": "user@example.com"},
    )
    assert log_path.exists()
    assert entry["level"] == "INFO"
    assert entry["event"] == "message_in"
    assert "time" in entry
    assert "0300-1234567" not in entry["text"]
    assert "[PHONE]" in entry["text"]
    assert len(entry["text"]) == 500
    assert entry["meta"]["email"] == "[EMAIL]"

    # Confirm valid JSON line written to disk
    loaded = json.loads(log_path.read_text(encoding="utf-8").strip())
    assert loaded["thread_id"] == "t-1"


def test_L4_guardrail_blocked_truncates_to_200(tmp_path):
    log_path = tmp_path / "copilot.jsonl"
    entry = log_event(
        log_path,
        "guardrail_blocked",
        level="WARNING",
        thread_id="t-1",
        rule="too_long",
        text="x" * 350,
    )
    assert len(entry["text"]) == 200


def test_L7_summarize_logs_missing_file_returns_zeros(tmp_path):
    assert summarize_logs(tmp_path / "missing.jsonl") == {
        "messages_in": 0,
        "messages_out": 0,
        "tool_calls": 0,
        "tool_errors": 0,
        "blocked": 0,
        "refunds_approved": 0,
        "refunds_rejected": 0,
        "errors": 0,
    }


def test_L7_L8_summarize_and_read_last(tmp_path):
    log_path = tmp_path / "copilot.jsonl"
    log_event(log_path, "message_in", level="INFO", thread_id="t1", text="hi")
    log_event(log_path, "message_out", level="INFO", thread_id="t1", text="hello")
    log_event(log_path, "tool_call", level="INFO", thread_id="t1", tool="get_order", args={}, ok=True, ms=12)
    log_event(log_path, "tool_call", level="INFO", thread_id="t1", tool="get_order", args={}, ok=False, ms=5)
    log_event(log_path, "guardrail_blocked", level="WARNING", thread_id="t1", rule="jailbreak", text="bad")
    log_event(log_path, "prompt_leak_blocked", level="WARNING", thread_id="t1")
    log_event(log_path, "approval", level="INFO", thread_id="t1", tool="issue_refund", decision="approve", reason="ok")
    log_event(log_path, "approval", level="INFO", thread_id="t1", tool="issue_refund", decision="reject", reason="no")
    log_event(log_path, "error", level="ERROR", thread_id="t1", where="tool", error="boom")

    summary = summarize_logs(log_path)
    assert summary == {
        "messages_in": 1,
        "messages_out": 1,
        "tool_calls": 2,
        "tool_errors": 1,
        "blocked": 2,
        "refunds_approved": 1,
        "refunds_rejected": 1,
        "errors": 1,
    }
    assert len(read_last_logs(log_path, limit=3)) == 3
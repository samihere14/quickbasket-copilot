from datetime import datetime
import json
from pathlib import Path
from typing import Any

from copilot.safety import mask_pii


def _sanitize(value: Any, max_text: int | None = None) -> Any:
    if isinstance(value, str):
        cleaned = mask_pii(value)
        if max_text is not None and len(cleaned) > max_text:
            return cleaned[:max_text]
        return cleaned
    if isinstance(value, dict):
        return {k: _sanitize(v, max_text=max_text) for k, v in value.items()}
    if isinstance(value, list):
        return [_sanitize(item, max_text=max_text) for item in value]
    return value


def log_event(
    path: str | Path,
    event: str,
    level: str = "INFO",
    **fields: Any,
) -> dict[str, Any]:
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)

    entry: dict[str, Any] = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "level": level.upper(),
        "event": event,
    }

    text_limit = 200 if event == "guardrail_blocked" else 500
    for key, value in fields.items():
        if key == "text" and isinstance(value, str):
            entry[key] = _sanitize(value, max_text=text_limit)
        else:
            entry[key] = _sanitize(value)

    with file_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    return entry


def summarize_logs(path: str | Path) -> dict[str, int]:
    summary = {
        "messages_in": 0,
        "messages_out": 0,
        "tool_calls": 0,
        "tool_errors": 0,
        "blocked": 0,
        "refunds_approved": 0,
        "refunds_rejected": 0,
        "errors": 0,
    }
    file_path = Path(path)
    if not file_path.exists():
        return summary

    with file_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            entry = json.loads(line)
            event = entry.get("event")
            level = entry.get("level")

            if event == "message_in":
                summary["messages_in"] += 1
            elif event == "message_out":
                summary["messages_out"] += 1
            elif event == "tool_call":
                summary["tool_calls"] += 1
                if entry.get("ok") is False:
                    summary["tool_errors"] += 1
            elif event in ("guardrail_blocked", "prompt_leak_blocked"):
                summary["blocked"] += 1
            elif event == "approval" and entry.get("tool") == "issue_refund":
                decision = entry.get("decision")
                if decision in ("approve", "auto"):
                    summary["refunds_approved"] += 1
                elif decision == "reject":
                    summary["refunds_rejected"] += 1

            if level == "ERROR":
                summary["errors"] += 1

    return summary


def read_last_logs(path: str | Path, limit: int = 20) -> list[dict[str, Any]]:
    file_path = Path(path)
    if not file_path.exists() or limit <= 0:
        return []

    lines = [line.strip() for line in file_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [json.loads(line) for line in lines[-limit:]]
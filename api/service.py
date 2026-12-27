from __future__ import annotations

import json
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command

from copilot.agent import build_agent
from copilot.customer_agent import build_customer_agent
from copilot.logs import log_event, read_last_logs
from copilot.safety import mask_pii
from copilot.store import Store

ThreadStatus = Literal["idle", "running", "awaiting_approval", "flagged"]


def _extract_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
            elif isinstance(block, str):
                parts.append(block)
        return "".join(parts)
    return str(content) if content is not None else ""


def _mask_obj(value: Any) -> Any:
    if isinstance(value, str):
        return mask_pii(value)
    if isinstance(value, dict):
        return {k: _mask_obj(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_mask_obj(v) for v in value]
    return value


@dataclass
class PendingApproval:
    approval_id: str
    thread_id: str
    tool_name: str
    args: dict[str, Any]
    amount: int | None
    reason: str
    created_at: float = field(default_factory=time.time)
    decided: bool = False
    decision: str | None = None
    decision_reason: str | None = None
    staff_name: str | None = None


@dataclass
class ThreadState:
    thread_id: str
    title: str = "New conversation"
    status: ThreadStatus = "idle"
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    messages: list[dict[str, Any]] = field(default_factory=list)
    pending_approval: PendingApproval | None = None
    flagged: bool = False
    flag_ticket_id: str | None = None


class ThreadBusyError(RuntimeError):
    pass


class PendingApprovalError(RuntimeError):
    pass


class ApprovalNotFoundError(KeyError):
    pass


class ApprovalConflictError(RuntimeError):
    pass


class ThreadNotFoundError(KeyError):
    pass


class CopilotService:
    def __init__(
        self,
        model: Any,
        data_dir: str | Path = "data",
        log_path: str | Path = "logs/copilot.jsonl",
        help_search: Any | None = None,
    ):
        self.data_dir = Path(data_dir)
        self.log_path = Path(log_path)
        self.store = Store(data_dir=self.data_dir)
        if help_search is not None:
            self.agent = build_customer_agent(
                model=model,
                store=self.store,
                help_search=help_search,
                log_path=self.log_path,
            )
        else:
            self.agent = build_agent(model=model, store=self.store, log_path=self.log_path)
        self.threads: dict[str, ThreadState] = {}
        self.decided_approvals: dict[str, PendingApproval] = {}
        self._locks: dict[str, threading.Lock] = {}
        self._global = threading.Lock()

    def _lock_for(self, thread_id: str) -> threading.Lock:
        with self._global:
            if thread_id not in self._locks:
                self._locks[thread_id] = threading.Lock()
            return self._locks[thread_id]

    def _get_thread(self, thread_id: str) -> ThreadState:
        thread = self.threads.get(thread_id)
        if not thread:
            raise ThreadNotFoundError(thread_id)
        return thread

    def create_thread(self) -> ThreadState:
        thread_id = str(uuid.uuid4())
        state = ThreadState(thread_id=thread_id)
        self.threads[thread_id] = state
        self._lock_for(thread_id)
        return state

    def list_threads(self) -> list[ThreadState]:
        return sorted(self.threads.values(), key=lambda t: t.updated_at, reverse=True)

    def get_thread(self, thread_id: str) -> ThreadState:
        return self._get_thread(thread_id)

    def get_audit(self, thread_id: str) -> list[dict[str, Any]]:
        if thread_id not in self.threads:
            raise ThreadNotFoundError(thread_id)
        entries = read_last_logs(self.log_path, limit=5000)
        return [e for e in entries if str(e.get("thread_id")) == thread_id]

    def _log_position(self) -> int:
        if not self.log_path.exists():
            return 0
        with self.log_path.open("rb") as f:
            f.seek(0, 2)
            return f.tell()

    def _read_new_log_events(self, pos: int) -> list[dict[str, Any]]:
        if not self.log_path.exists():
            return []
        events: list[dict[str, Any]] = []
        with self.log_path.open("r", encoding="utf-8") as f:
            f.seek(pos)
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    events.append(json.loads(line))
                except Exception:
                    continue
        return events

    def _apply_flag_from_events(self, thread: ThreadState, events: list[dict[str, Any]]) -> dict[str, Any] | None:
        for e in events:
            if e.get("event") == "chat_flagged":
                thread.flagged = True
                thread.status = "flagged"
                thread.flag_ticket_id = e.get("ticket_id")
                return {"ticket_id": e.get("ticket_id")}
        return None

    def _build_approval(self, thread: ThreadState, req: dict[str, Any]) -> PendingApproval:
        args = req.get("args") or {}
        order_id = str(args.get("order_id", ""))
        sku = str(args.get("sku", ""))
        reason = str(args.get("reason", ""))
        amount = None
        try:
            check = self.store.check_refund(order_id, sku, reason)
            amount = int(check.get("amount") or 0)
        except Exception:
            amount = None
        return PendingApproval(
            approval_id=str(uuid.uuid4()),
            thread_id=thread.thread_id,
            tool_name=str(req.get("name", "issue_refund")),
            args={k: _mask_obj(v) for k, v in args.items()},
            amount=amount,
            reason=reason,
        )

    def _sse(self, event: str, data: dict[str, Any]) -> str:
        return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    def _status_for_thread(self, thread: ThreadState) -> ThreadStatus:
        if thread.pending_approval and not thread.pending_approval.decided:
            return "awaiting_approval"
        if thread.flagged:
            return "flagged"
        return "idle"

    def _stream_agent(self, thread: ThreadState, payload: Any, config: dict[str, Any], *, emit_run_started: bool = True):
        thread.status = "running"
        thread.updated_at = time.time()
        start_pos = self._log_position()
        if emit_run_started:
            yield self._sse("run_started", {"thread_id": thread.thread_id})

        final_reply = ""
        interrupts: list[Any] = []
        pending_tools: dict[str, dict[str, Any]] = {}
        seen_tool_calls: set[str] = set()

        try:
            for chunk in self.agent.stream(payload, config=config):
                if "__interrupt__" in chunk:
                    interrupts.extend(chunk["__interrupt__"])
                    continue
                for node_name, node_output in chunk.items():
                    if not isinstance(node_output, dict):
                        continue
                    msgs = node_output.get("messages", [])
                    if not isinstance(msgs, list):
                        continue
                    for msg in msgs:
                        if isinstance(msg, AIMessage):
                            for tc in (msg.tool_calls or []):
                                tc_id = str(tc.get("id") or f"{tc.get('name')}:{len(seen_tool_calls)}")
                                if tc_id in seen_tool_calls:
                                    continue
                                seen_tool_calls.add(tc_id)
                                name = str(tc.get("name") or "tool")
                                args = tc.get("args") or {}
                                pending_tools[tc_id] = {"name": name, "args": args, "started": time.perf_counter()}
                                yield self._sse("tool_started", {"thread_id": thread.thread_id, "tool": name, "args": _mask_obj(args)})
                            if msg.content and not getattr(msg, "tool_calls", None):
                                final_reply = _extract_text(msg.content)
                        elif isinstance(msg, ToolMessage):
                            tc_id = str(getattr(msg, "tool_call_id", "") or "")
                            name = str(getattr(msg, "name", "") or (pending_tools.get(tc_id, {}).get("name")) or "tool")
                            started = pending_tools.get(tc_id, {}).get("started")
                            ms = round((time.perf_counter() - started) * 1000, 2) if started else None
                            raw = msg.content
                            parsed: Any = raw
                            if isinstance(raw, str):
                                try:
                                    parsed = json.loads(raw)
                                except Exception:
                                    parsed = raw
                            ok = not (isinstance(parsed, dict) and parsed.get("ok") is False)
                            yield self._sse(
                                "tool_finished",
                                {
                                    "thread_id": thread.thread_id,
                                    "tool": name,
                                    "args": _mask_obj(pending_tools.get(tc_id, {}).get("args", {})),
                                    "result": _mask_obj(parsed),
                                    "ms": ms,
                                    "ok": ok,
                                },
                            )

            new_events = self._read_new_log_events(start_pos)
            guardrail_events = [e for e in new_events if e.get("event") in ("guardrail_blocked", "prompt_leak_blocked")]
            flag_info = self._apply_flag_from_events(thread, new_events)
            for e in guardrail_events:
                if e.get("event") == "guardrail_blocked":
                    yield self._sse("guardrail_blocked", {"thread_id": thread.thread_id, "kind": e.get("rule", "input")})
                else:
                    yield self._sse("guardrail_blocked", {"thread_id": thread.thread_id, "kind": "prompt_leak"})
            if flag_info:
                yield self._sse("chat_flagged", {"thread_id": thread.thread_id, "ticket_id": flag_info.get("ticket_id")})

            if interrupts:
                intr = interrupts[0]
                action_reqs = intr.value.get("action_requests", []) if isinstance(getattr(intr, "value", None), dict) else []
                if action_reqs:
                    req = action_reqs[0]
                    approval = self._build_approval(thread, req)
                    thread.pending_approval = approval
                    thread.status = "awaiting_approval"
                    thread.updated_at = time.time()
                    yield self._sse(
                        "approval_required",
                        {
                            "thread_id": thread.thread_id,
                            "approval_id": approval.approval_id,
                            "tool": approval.tool_name,
                            "order_id": approval.args.get("order_id"),
                            "sku": approval.args.get("sku"),
                            "amount": approval.amount,
                            "reason": approval.reason,
                            "args": approval.args,
                        },
                    )
                    yield self._sse("run_finished", {"thread_id": thread.thread_id, "status": thread.status})
                    return

            if final_reply:
                safe_reply = mask_pii(final_reply)
                thread.messages.append({"role": "assistant", "text": safe_reply})
                yield self._sse("assistant_message", {"thread_id": thread.thread_id, "text": safe_reply})
                log_event(self.log_path, "message_out", level="INFO", thread_id=thread.thread_id, text=safe_reply)

            thread.status = self._status_for_thread(thread)
            thread.updated_at = time.time()
            yield self._sse("run_finished", {"thread_id": thread.thread_id, "status": thread.status})
        except Exception as exc:
            log_event(self.log_path, "error", level="ERROR", thread_id=thread.thread_id, where="api:stream", error=str(exc))
            thread.status = self._status_for_thread(thread)
            thread.updated_at = time.time()
            yield self._sse("error", {"thread_id": thread.thread_id, "code": "agent_error", "message": "Sorry, something went wrong. Please try again.", "retryable": True})
            yield self._sse("run_finished", {"thread_id": thread.thread_id, "status": thread.status})

    def send_message_stream(self, thread_id: str, text: str):
        thread = self._get_thread(thread_id)
        lock = self._lock_for(thread_id)
        if not lock.acquire(blocking=False):
            raise ThreadBusyError("Thread is busy")
        try:
            if thread.pending_approval and not thread.pending_approval.decided:
                raise PendingApprovalError("Approval pending")
            if thread.status == "running":
                raise ThreadBusyError("Thread is running")
            raw_text = text or ""
            masked = mask_pii(raw_text)
        except Exception:
            lock.release()
            raise

        def gen():
            try:
                log_event(self.log_path, "message_in", level="INFO", thread_id=thread_id, text=masked, chars=len(raw_text))
                thread.messages.append({"role": "user", "text": masked})
                if thread.title == "New conversation":
                    title = masked.strip().replace("\n", " ")
                    thread.title = (title[:60] + ("..." if len(title) > 60 else "")) or "New conversation"
                thread.updated_at = time.time()
                yield self._sse("user_message", {"thread_id": thread_id, "text": masked})
                config = {"configurable": {"thread_id": thread_id}}
                payload = {"messages": [HumanMessage(content=raw_text)]}
                for event in self._stream_agent(thread, payload, config, emit_run_started=True):
                    yield event
            finally:
                lock.release()

        return gen()

    def decide_approval_stream(self, thread_id: str, approval_id: str, decision: str, reason: str, staff_name: str):
        thread = self._get_thread(thread_id)
        lock = self._lock_for(thread_id)
        if not lock.acquire(blocking=False):
            raise ThreadBusyError("Thread is busy")
        try:
            pending = thread.pending_approval
            if not pending or pending.approval_id != approval_id:
                if approval_id in self.decided_approvals:
                    raise ApprovalConflictError("Approval already decided")
                raise ApprovalConflictError("Approval is stale or unknown")
            if pending.decided:
                raise ApprovalConflictError("Approval already decided")
            if decision not in ("approve", "reject"):
                raise ValueError("Invalid decision")
            # mark decided eagerly for idempotency
            pending.decided = True
            pending.decision = decision
            pending.decision_reason = reason
            pending.staff_name = staff_name
            thread.updated_at = time.time()
            self.decided_approvals[approval_id] = pending
            # capture values needed inside generator
            tool_name = pending.tool_name
            args = dict(pending.args)
            amount = pending.amount
        except Exception:
            lock.release()
            raise

        def gen():
            try:
                log_event(self.log_path, "approval", level="INFO", thread_id=thread_id, tool=tool_name,
                          decision=decision, reason=reason, staff_name=staff_name, approval_id=approval_id,
                          order_id=args.get("order_id"), sku=args.get("sku"), amount=amount)
                config = {"configurable": {"thread_id": thread_id}}
                if decision == "approve":
                    payload = Command(resume={"decisions": [{"type": "approve"}]})
                else:
                    msg = f"Refund rejected by staff: {reason}" if reason else "Refund rejected by staff"
                    payload = Command(resume={"decisions": [{"type": "reject", "message": msg}]})
                thread.pending_approval = None
                for event in self._stream_agent(thread, payload, config, emit_run_started=True):
                    yield event
            finally:
                lock.release()

        return gen()
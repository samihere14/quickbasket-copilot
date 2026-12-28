from __future__ import annotations

import json
import os
import re
import secrets
import time
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from api.fake_model import ScriptedFakeChatModel
from api.service import (
    ApprovalConflictError,
    CopilotService,
    PendingApprovalError,
    ThreadBusyError,
    ThreadNotFoundError,
)
from copilot.customer_agent import build_customer_agent
from copilot.logs import log_event
from copilot.safety import mask_pii
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage


def _default_fake_model() -> ScriptedFakeChatModel:
    # A small scripted model; the real demo wiring will use a dynamic per-request fake in tests.
    # For generic local UI demo, it answers plainly without tool calls.
    return ScriptedFakeChatModel(replies=[AIMessage(content="Hello! I can help with QuickBasket orders, products, delivery, and refunds.")])


def _build_model() -> Any:
    mode = os.getenv("COPILOT_MODE", "fake").lower()
    if mode == "real":
        from copilot.config import get_model

        return get_model()
    # fake mode: deterministic scripted model
    return _default_fake_model()


def _build_help_search() -> Any | None:
    mode = os.getenv("COPILOT_MODE", "fake").lower()
    if mode == "real":
        from copilot.config import get_embeddings, get_vector_client
        from copilot.knowledge import HelpSearch

        client = get_vector_client()
        collection = os.getenv("QDRANT_COLLECTION", "quickbasket_help")
        min_score = float(os.getenv("MIN_SCORE", "0.7"))
        return HelpSearch(client, get_embeddings(), collection, min_score)
    return None


class MessageIn(BaseModel):
    text: str = Field(default="", max_length=5000)


class ApprovalIn(BaseModel):
    decision: Literal["approve", "reject"]
    reason: str = ""
    staff_name: str = "Demo Staff"


class CustomerLoginIn(BaseModel):
    customer_id: str
    last4: str


class CustomerChatIn(BaseModel):
    chat_id: str
    message: str = Field(default="", max_length=5000)


class _CustomerScopedStore:
    def __init__(
        self,
        store: Any,
        order_ids: set[str],
        ticket_ids: set[str],
    ) -> None:
        self._store = store
        self._order_ids = {order_id.upper() for order_id in order_ids}
        self._ticket_ids = ticket_ids

    def _owns_order(self, order_id: str) -> bool:
        order = self._store.get_order(order_id)
        return bool(order and str(order["order_id"]).upper() in self._order_ids)

    def get_order(self, order_id: str) -> dict[str, Any] | None:
        if not self._owns_order(order_id):
            return None
        return self._store.get_order(order_id)

    def find_products(self, query: str) -> list[dict[str, Any]]:
        return self._store.find_products(query)

    def check_refund(self, order_id: str, sku: str, reason: str) -> dict[str, Any]:
        if not self._owns_order(order_id):
            return {"eligible": False, "amount": 0, "message": "Order not found."}
        return self._store.check_refund(order_id, sku, reason)

    def issue_refund(self, order_id: str, sku: str, reason: str) -> dict[str, Any]:
        if not self._owns_order(order_id):
            return {"ok": False, "error": "Order not found."}
        return self._store.issue_refund(order_id, sku, reason)

    def create_ticket(
        self,
        summary: str,
        category: str,
        priority: str,
        order_id: str | None = None,
    ) -> dict[str, Any]:
        if order_id and not self._owns_order(order_id):
            return {"ok": False, "error": "Order ID not found."}
        result = self._store.create_ticket(
            summary,
            category,
            priority,
            order_id=order_id,
        )
        if result.get("ok") and result.get("ticket_id"):
            self._ticket_ids.add(str(result["ticket_id"]))
        return result

    def list_tickets(self) -> list[dict[str, Any]]:
        return [
            ticket
            for ticket in self._store.list_tickets()
            if ticket.get("ticket_id") in self._ticket_ids
        ]


class _UnavailableHelpSearch:
    def search(self, query: str) -> dict[str, Any]:
        return {
            "found": False,
            "results": [],
            "error": "Help search is not configured.",
        }


def _message_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            block.get("text", "")
            for block in content
            if isinstance(block, dict) and block.get("type") == "text"
        )
    return str(content) if content is not None else ""


def create_app(
    *,
    model: Any | None = None,
    help_search: Any | None = None,
    data_dir: str | Path = "data",
    log_path: str | Path = "logs/copilot.jsonl",
    customers: list[dict[str, Any]] | dict[str, dict[str, Any]] | None = None,
    max_messages: int | None = None,
) -> FastAPI:
    customer_sessions: dict[str, str] = {}
    customer_failures: dict[str, deque[float]] = {}
    customer_locks: dict[str, float] = {}
    customer_message_times: dict[str, deque[float]] = {}
    customer_ticket_ids: dict[str, set[str]] = {}
    customer_agents: dict[str, Any] = {}
    customer_records: dict[str, dict[str, Any]] = {}
    customer_data_error: str | None = None
    message_limit = max_messages
    if message_limit is None:
        message_limit = int(os.getenv("MAX_MESSAGES_PER_10_MIN", "20"))
    if message_limit < 1:
        raise ValueError("max_messages must be greater than zero")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        nonlocal customer_data_error
        resolved_help_search = help_search if help_search is not None else _build_help_search()
        resolved_model = model if model is not None else _build_model()
        app.state.service = CopilotService(
            model=resolved_model,
            data_dir=data_dir,
            log_path=log_path,
            help_search=resolved_help_search,
        )
        app.state.model = resolved_model
        app.state.help_search = resolved_help_search
        if customers is None:
            customer_path = Path(data_dir) / "customers.json"
            if customer_path.is_file():
                records = json.loads(customer_path.read_text(encoding="utf-8"))
            else:
                records = []
                customer_data_error = "Customer login data is unavailable."
        elif isinstance(customers, dict):
            customer_data_error = None
            records = [
                {**record, "customer_id": customer_id}
                for customer_id, record in customers.items()
            ]
        else:
            customer_data_error = None
            records = customers
        customer_records.update(
            {str(record["customer_id"]).upper(): dict(record) for record in records}
        )
        yield

    app = FastAPI(title="QuickBasket Support Copilot API", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def svc() -> CopilotService:
        return app.state.service

    def authenticated_customer(authorization: str | None) -> str:
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(status_code=401, detail="Authentication required.")
        token = authorization[7:].strip()
        customer_id = customer_sessions.get(token)
        if customer_id is None:
            raise HTTPException(status_code=401, detail="Authentication required.")
        return customer_id

    def thread_to_dict(t: Any) -> dict[str, Any]:
        pending = None
        if t.pending_approval and not t.pending_approval.decided:
            p = t.pending_approval
            pending = {
                "approval_id": p.approval_id,
                "tool": p.tool_name,
                "order_id": p.args.get("order_id"),
                "sku": p.args.get("sku"),
                "amount": p.amount,
                "reason": p.reason,
                "args": p.args,
            }
        return {
            "thread_id": t.thread_id,
            "title": mask_pii(t.title),
            "status": t.status,
            "flagged": t.flagged,
            "flag_ticket_id": t.flag_ticket_id,
            "pending_approval": pending,
            "messages": [{"role": m["role"], "text": mask_pii(m.get("text", ""))} for m in t.messages],
            "updated_at": t.updated_at,
        }

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "service": "quickbasket-copilot-api"}

    @app.post("/api/login")
    def customer_login(body: CustomerLoginIn) -> dict[str, str]:
        if customer_data_error is not None:
            raise HTTPException(status_code=503, detail=customer_data_error)
        customer_id = body.customer_id.strip().upper()
        now = time.monotonic()
        failures = customer_failures.setdefault(customer_id, deque())
        while failures and now - failures[0] >= 600:
            failures.popleft()

        locked_until = customer_locks.get(customer_id, 0.0)
        if locked_until > now:
            log_event(
                log_path,
                "login",
                level="WARNING",
                customer_id=customer_id,
                ok=False,
            )
            raise HTTPException(
                status_code=429,
                detail="Too many failed login attempts. Try again later.",
            )
        customer_locks.pop(customer_id, None)

        record = customer_records.get(customer_id)
        expected_last4 = (
            re.sub(r"\D", "", str(record.get("phone", "")))[-4:]
            if record is not None
            else ""
        )
        supplied_last4 = re.sub(r"\D", "", body.last4)
        if not record or not expected_last4 or supplied_last4 != expected_last4:
            failures.append(now)
            log_event(
                log_path,
                "login",
                level="WARNING",
                customer_id=customer_id,
                ok=False,
            )
            if len(failures) >= 5:
                customer_locks[customer_id] = now + 600
                raise HTTPException(
                    status_code=429,
                    detail="Too many failed login attempts. Try again later.",
                )
            raise HTTPException(
                status_code=401,
                detail="Wrong customer ID or digits.",
            )

        failures.clear()
        token = secrets.token_urlsafe(32)
        customer_sessions[token] = customer_id
        log_event(
            log_path,
            "login",
            level="INFO",
            customer_id=customer_id,
            ok=True,
        )
        return {
            "token": token,
            "customer_id": customer_id,
            "name": str(record.get("name", "")),
        }

    @app.post("/api/logout")
    def customer_logout(
        authorization: str | None = Header(default=None),
    ) -> dict[str, bool]:
        authenticated_customer(authorization)
        token = authorization[7:].strip()
        customer_sessions.pop(token, None)
        return {"ok": True}

    @app.post("/api/chat")
    def customer_chat(
        body: CustomerChatIn,
        authorization: str | None = Header(default=None),
    ) -> dict[str, Any]:
        customer_id = authenticated_customer(authorization)
        now = time.monotonic()
        sent_messages = customer_message_times.setdefault(customer_id, deque())
        while sent_messages and now - sent_messages[0] >= 600:
            sent_messages.popleft()
        if len(sent_messages) >= message_limit:
            log_event(
                log_path,
                "rate_limited",
                level="WARNING",
                customer_id=customer_id,
            )
            raise HTTPException(
                status_code=429,
                detail="Message limit reached. Please wait before sending another message.",
            )
        sent_messages.append(now)

        thread_id = f"{customer_id}:{body.chat_id}"
        log_event(
            log_path,
            "message_in",
            level="INFO",
            customer_id=customer_id,
            thread_id=thread_id,
            text=mask_pii(body.message),
            chars=len(body.message),
        )
        agent = customer_agents.get(customer_id)
        if agent is None:
            record = customer_records[customer_id]
            scoped_store = _CustomerScopedStore(
                svc().store,
                set(record.get("order_ids", [])),
                customer_ticket_ids.setdefault(customer_id, set()),
            )
            agent = build_customer_agent(
                model=app.state.model,
                store=scoped_store,
                help_search=app.state.help_search or _UnavailableHelpSearch(),
                log_path=log_path,
            )
            customer_agents[customer_id] = agent

        agent_config = {"configurable": {"thread_id": thread_id}}
        previous_state = agent.get_state(agent_config)
        previous_message_count = len(previous_state.values.get("messages", []))
        result = agent.invoke(
            {"messages": [HumanMessage(content=body.message)]},
            config=agent_config,
        )
        reply = ""
        sources: list[str] = []
        ticket: dict[str, str] | None = None
        messages = result.get("messages", [])[previous_message_count:]
        for message in messages:
            if isinstance(message, AIMessage) and message.content and not message.tool_calls:
                reply = _message_text(message.content)
            elif isinstance(message, ToolMessage):
                try:
                    tool_result = json.loads(_message_text(message.content))
                except (TypeError, ValueError):
                    continue
                if message.name == "search_help" and isinstance(tool_result, dict):
                    for item in tool_result.get("results", []):
                        if isinstance(item, dict) and isinstance(item.get("source"), str):
                            sources.append(item["source"])
                elif (
                    message.name == "create_ticket"
                    and isinstance(tool_result, dict)
                    and tool_result.get("ok")
                    and tool_result.get("ticket_id")
                ):
                    ticket = {
                        "ticket_id": str(tool_result["ticket_id"]),
                        "status": "open",
                    }

        if not reply and result.get("__interrupt__"):
            reply = "Your request is waiting for staff review."
        if not reply:
            reply = "I could not complete that request. Please contact support."
        safe_reply = mask_pii(reply)
        if ticket and ticket["ticket_id"] not in safe_reply:
            safe_reply = (
                f"{safe_reply} Support ticket {ticket['ticket_id']} is open. "
                "Our team replies within 24 hours."
            )
        log_event(
            log_path,
            "message_out",
            level="INFO",
            customer_id=customer_id,
            thread_id=thread_id,
            text=safe_reply,
        )
        return {
            "chat_id": body.chat_id,
            "reply": safe_reply,
            "sources": list(dict.fromkeys(sources)),
            "ticket": ticket,
        }

    @app.get("/api/tickets")
    def customer_tickets(
        authorization: str | None = Header(default=None),
    ) -> dict[str, list[dict[str, Any]]]:
        customer_id = authenticated_customer(authorization)
        return {
            "tickets": [
                mask_pii_obj(ticket)
                for ticket in svc().store.list_tickets()
                if ticket.get("ticket_id")
                in customer_ticket_ids.get(customer_id, set())
            ]
        }

    @app.get("/api/_debug_model")
    def debug_model() -> dict[str, Any]:
        return {"mode": os.getenv("COPILOT_MODE", "unset"), "service": str(type(svc())), "model": str(type(svc().agent))}

    @app.post("/api/threads")
    def create_thread() -> dict[str, Any]:
        t = svc().create_thread()
        return thread_to_dict(t)

    @app.get("/api/threads")
    def list_threads() -> list[dict[str, Any]]:
        return [thread_to_dict(t) for t in svc().list_threads()]

    @app.get("/api/threads/{thread_id}")
    def get_thread(thread_id: str) -> dict[str, Any]:
        try:
            return thread_to_dict(svc().get_thread(thread_id))
        except ThreadNotFoundError:
            raise HTTPException(status_code=404, detail={"code": "thread_not_found", "message": "Conversation not found. It may have been lost on server restart."})

    @app.get("/api/threads/{thread_id}/audit")
    def get_audit(thread_id: str) -> list[dict[str, Any]]:
        try:
            return svc().get_audit(thread_id)
        except ThreadNotFoundError:
            raise HTTPException(status_code=404, detail={"code": "thread_not_found", "message": "Conversation not found. It may have been lost on server restart."})

    @app.post("/api/threads/{thread_id}/messages")
    def post_message(thread_id: str, body: MessageIn):
        try:
            # validate thread exists first
            svc().get_thread(thread_id)
        except ThreadNotFoundError:
            raise HTTPException(status_code=404, detail={"code": "thread_not_found", "message": "Conversation not found. It may have been lost on server restart."})
        try:
            stream = svc().send_message_stream(thread_id, body.text)
            return StreamingResponse(stream, media_type="text/event-stream")
        except PendingApprovalError:
            raise HTTPException(status_code=409, detail={"code": "approval_pending", "message": "An approval is pending for this conversation. Resolve it before sending a new message."})
        except ThreadBusyError:
            raise HTTPException(status_code=409, detail={"code": "thread_busy", "message": "This conversation is already processing. Please wait for the current run to finish."})

    @app.post("/api/threads/{thread_id}/approvals/{approval_id}")
    def post_approval(thread_id: str, approval_id: str, body: ApprovalIn):
        try:
            svc().get_thread(thread_id)
        except ThreadNotFoundError:
            raise HTTPException(status_code=404, detail={"code": "thread_not_found", "message": "Conversation not found. It may have been lost on server restart."})
        # basic validation
        reason = (body.reason or "").strip()
        staff_name = (body.staff_name or "").strip() or "Demo Staff"
        if not reason:
            raise HTTPException(status_code=400, detail={"code": "reason_required", "message": "A reason is required for the audit trail."})
        try:
            stream = svc().decide_approval_stream(thread_id, approval_id, body.decision, reason, staff_name)
            return StreamingResponse(stream, media_type="text/event-stream")
        except ApprovalConflictError as e:
            raise HTTPException(status_code=409, detail={"code": "approval_conflict", "message": str(e)})
        except ThreadBusyError:
            raise HTTPException(status_code=409, detail={"code": "thread_busy", "message": "This conversation is already processing. Please wait."})

    @app.get("/api/orders/{order_id}")
    def get_order(order_id: str) -> dict[str, Any]:
        order = svc().store.get_order(order_id)
        if not order:
            raise HTTPException(status_code=404, detail={"code": "order_not_found", "message": "Order not found."})
        # order is already masked by store (phone/note). Mask any stray strings defensively.
        return mask_pii_obj(order)

    @app.get("/api/products")
    def get_products(q: str = Query(default="")) -> list[dict[str, Any]]:
        return svc().store.find_products(q)

    return app


def mask_pii_obj(value: Any) -> Any:
    if isinstance(value, str):
        return mask_pii(value)
    if isinstance(value, dict):
        return {k: mask_pii_obj(v) for k, v in value.items()}
    if isinstance(value, list):
        return [mask_pii_obj(v) for v in value]
    return value


app = create_app()
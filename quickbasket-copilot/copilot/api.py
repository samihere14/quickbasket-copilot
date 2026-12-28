from __future__ import annotations

import os
from pathlib import Path
import secrets
import time
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from copilot.config import get_chat_model, get_embeddings, get_vector_client
from copilot.customer_agent import (
    build_customer_agent,
    chat_once,
    check_login,
    load_customers,
)
from copilot.knowledge import HelpSearch
from copilot.logs import log_event
from copilot.store import Store
from copilot.tickets import TicketDesk, detect_handover

_WINDOW_SECONDS = 600
_MAX_FAILED_LOGINS = 5


class LoginRequest(BaseModel):
    customer_id: str
    last4: str


class ChatRequest(BaseModel):
    chat_id: str
    message: str


def _extract_bearer(authorization: str | None) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Not authenticated.")
    token = authorization[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated.")
    return token


def create_app(
    model: Any = None,
    store: Any = None,
    desk: Any = None,
    search: Any = None,
    customers: dict[str, dict[str, Any]] | None = None,
    log_path: str | Path = "logs/copilot.jsonl",
    frontend_origin: str | None = None,
    max_messages: int | None = None,
) -> FastAPI:
    effective_customers = customers if customers is not None else load_customers()
    effective_store = (
        store
        if store is not None
        else Store(data_dir="data", db_path=os.getenv("DB_PATH") or None)
    )
    effective_desk = (
        desk
        if desk is not None
        else TicketDesk(db_path=os.getenv("DB_PATH", "db/quickbasket.db"))
    )
    if search is None:
        client = get_vector_client()
        embeddings = get_embeddings()
        effective_search = HelpSearch(
            client=client,
            embeddings=embeddings,
            collection=os.getenv("QDRANT_COLLECTION", "quickbasket_help"),
            min_score=float(os.getenv("MIN_SCORE", "0.6")),
        )
    else:
        effective_search = search

    effective_model = model if model is not None else get_chat_model()
    effective_origin = frontend_origin or os.getenv("FRONTEND_ORIGIN", "http://localhost:3000")
    effective_max_msgs = (
        int(max_messages)
        if max_messages is not None
        else int(os.getenv("MAX_MESSAGES_PER_10_MIN", "20"))
    )

    agent = build_customer_agent(
        model=effective_model,
        store=effective_store,
        desk=effective_desk,
        search=effective_search,
        customers=effective_customers,
        log_path=log_path,
    )

    sessions: dict[str, str] = {}
    msg_timestamps: dict[str, list[float]] = {}
    failed_logins: dict[str, list[float]] = {}
    locked_until: dict[str, float] = {}

    app = FastAPI(title="QuickBasket Customer Assistant API")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[effective_origin],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def _current_customer(authorization: str | None = Header(default=None)) -> str:
        token = _extract_bearer(authorization)
        cid = sessions.get(token)
        if not cid:
            raise HTTPException(status_code=401, detail="Not authenticated.")
        return cid

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/login")
    def login(body: LoginRequest) -> dict[str, str]:
        cid = body.customer_id.strip().upper()
        now = time.time()

        until = locked_until.get(cid, 0.0)
        if now < until:
            log_event(log_path, "rate_limited", level="WARNING", customer_id=cid)
            raise HTTPException(status_code=429, detail="Too many failed logins. Try again later.")

        if not check_login(effective_customers, cid, body.last4):
            attempts = [t for t in failed_logins.get(cid, []) if now - t < _WINDOW_SECONDS]
            attempts.append(now)
            failed_logins[cid] = attempts
            if len(attempts) >= _MAX_FAILED_LOGINS:
                locked_until[cid] = now + _WINDOW_SECONDS
                log_event(log_path, "rate_limited", level="WARNING", customer_id=cid)
                raise HTTPException(status_code=429, detail="Too many failed logins. Try again later.")
            log_event(log_path, "login", level="WARNING", customer_id=cid, ok=False)
            raise HTTPException(status_code=401, detail="Wrong customer ID or digits.")

        failed_logins.pop(cid, None)
        locked_until.pop(cid, None)
        token = secrets.token_urlsafe(32)
        sessions[token] = cid
        log_event(log_path, "login", customer_id=cid, ok=True)
        return {
            "token": token,
            "customer_id": cid,
            "name": effective_customers[cid].get("name", cid),
        }

    @app.post("/api/logout")
    def logout(authorization: str | None = Header(default=None)) -> dict[str, bool]:
        token = _extract_bearer(authorization)
        if token not in sessions:
            raise HTTPException(status_code=401, detail="Not authenticated.")
        sessions.pop(token, None)
        return {"ok": True}

    @app.post("/api/chat")
    def chat(body: ChatRequest, customer_id: str = Depends(_current_customer)) -> dict[str, Any]:
        now = time.time()
        history = [t for t in msg_timestamps.get(customer_id, []) if now - t < _WINDOW_SECONDS]
        if len(history) >= effective_max_msgs:
            log_event(log_path, "rate_limited", level="WARNING", customer_id=customer_id)
            raise HTTPException(
                status_code=429,
                detail="Too many messages. Please wait a few minutes and try again.",
            )
        history.append(now)
        msg_timestamps[customer_id] = history

        handover_reason = detect_handover(body.message)
        handover_ticket: dict[str, str] | None = None
        if handover_reason is not None:
            t_res = effective_desk.create(
                customer_id=customer_id,
                reason=handover_reason,
                summary=body.message[:200],
                chat_summary=body.message[:500],
            )
            if t_res.get("ok"):
                handover_ticket = {
                    "ticket_id": t_res["ticket_id"],
                    "status": t_res["status"],
                }
                log_event(
                    log_path,
                    "escalated",
                    customer_id=customer_id,
                    reason=handover_reason,
                    ticket_id=t_res["ticket_id"],
                )

        try:
            out = chat_once(agent, customer_id, body.chat_id, body.message)
        except Exception as exc:
            log_event(log_path, "error", level="ERROR", customer_id=customer_id, error=str(exc)[:200])
            out = {
                "reply": "Sorry, something went wrong on our side. Would you like me to open a support ticket?",
                "sources": [],
                "ticket": None,
            }

        ticket = out.get("ticket") or handover_ticket
        reply = out.get("reply", "")
        if ticket is not None:
            footer = (
                f"\n\nTicket {ticket['ticket_id']} ({ticket['status']}). "
                "Our team replies within 24 hours."
            )
            if ticket["ticket_id"] not in reply:
                reply = f"{reply}{footer}".strip()

        return {
            "chat_id": body.chat_id,
            "reply": reply,
            "sources": out.get("sources", []),
            "ticket": ticket,
        }

    @app.get("/api/tickets")
    def tickets(customer_id: str = Depends(_current_customer)) -> dict[str, list[dict[str, Any]]]:
        return {"tickets": effective_desk.for_customer(customer_id)}

    return app
from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query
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
from copilot.safety import mask_pii
from langchain_core.messages import AIMessage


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


def create_app(
    *,
    model: Any | None = None,
    help_search: Any | None = None,
    data_dir: str | Path = "data",
    log_path: str | Path = "logs/copilot.jsonl",
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        resolved_help_search = help_search if help_search is not None else _build_help_search()
        app.state.service = CopilotService(
            model=model or _build_model(),
            data_dir=data_dir,
            log_path=log_path,
            help_search=resolved_help_search,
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
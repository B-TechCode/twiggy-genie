from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.approval_service import approve_pending_order
from app.agent.errors import GenieError
from app.agent.mcp_client import sanitize_tool_data
from app.agent.runtime import AgentRuntime
from app.auth.dependencies import get_current_user
from app.config import get_settings
from app.database import get_db
from app.models import ChatMessage, Conversation, OrderApproval, User
from app.schemas.chat import (
    ChatEvent,
    ChatMessageRequest,
    ConversationCreateRequest,
    EVENT_DATA_MODELS,
    OrderApprovalRequest,
)
from app.utils.datetime import serialize_utc_datetime


router = APIRouter(prefix="/api/chat", tags=["Genie Chat"])
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ChatAuth:
    user: User
    bearer_token: str


def get_chat_auth(
    authorization: str | None = Header(default=None),
    user: User = Depends(get_current_user),
) -> ChatAuth:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid bearer token")
    return ChatAuth(
        user=user,
        bearer_token=authorization.split(" ", 1)[1].strip(),
    )


def get_agent_runtime() -> AgentRuntime:
    return AgentRuntime()


def _owned_conversation(
    db: Session,
    conversation_id: str,
    user_id: int,
) -> Conversation:
    conversation = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
        )
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conversation


@router.post("/conversations", status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: ConversationCreateRequest,
    auth: ChatAuth = Depends(get_chat_auth),
    db: Session = Depends(get_db),
):
    conversation = Conversation(
        id=str(uuid4()),
        user_id=auth.user.id,
        title=payload.title,
        state={"session_restrictions": {}, "verified_dishes": {}, "verified_restaurants": {}},
    )
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return {
        "id": conversation.id,
        "title": conversation.title,
        "version": conversation.version,
        "created_at": serialize_utc_datetime(conversation.created_at),
        "updated_at": serialize_utc_datetime(conversation.updated_at),
    }


@router.get("/conversations")
def list_conversations(
    auth: ChatAuth = Depends(get_chat_auth),
    db: Session = Depends(get_db),
):
    conversations = list(
        db.scalars(
            select(Conversation)
            .where(Conversation.user_id == auth.user.id)
            .order_by(Conversation.updated_at.desc())
            .limit(100)
        )
    )
    return {
        "items": [
            {
                "id": conversation.id,
                "title": conversation.title,
                "version": conversation.version,
                "created_at": serialize_utc_datetime(conversation.created_at),
                "updated_at": serialize_utc_datetime(conversation.updated_at),
            }
            for conversation in conversations
        ],
        "total": len(conversations),
    }


@router.get("/conversations/{conversation_id}")
def get_conversation(
    conversation_id: str,
    auth: ChatAuth = Depends(get_chat_auth),
    db: Session = Depends(get_db),
):
    conversation = _owned_conversation(db, conversation_id, auth.user.id)
    messages = list(
        db.scalars(
            select(ChatMessage)
            .where(
                ChatMessage.conversation_id == conversation.id,
                ChatMessage.user_id == auth.user.id,
            )
            .order_by(ChatMessage.created_at, ChatMessage.id)
            .limit(500)
        )
    )
    pending = db.scalar(
        select(OrderApproval)
        .where(
            OrderApproval.conversation_id == conversation.id,
            OrderApproval.user_id == auth.user.id,
            OrderApproval.status.in_(
                ("WAITING_APPROVAL", "WAITING_SECOND_APPROVAL")
            ),
        )
        .order_by(OrderApproval.created_at.desc())
    )
    return {
        "id": conversation.id,
        "title": conversation.title,
        "version": conversation.version,
        "state": {
            "session_restrictions": (conversation.state or {}).get(
                "session_restrictions",
                {},
            ),
            "verified_dishes": (conversation.state or {}).get(
                "verified_dishes",
                {},
            ),
            "verified_restaurants": (conversation.state or {}).get(
                "verified_restaurants",
                {},
            ),
        },
        "messages": [
            {
                "id": row.id,
                "role": row.role,
                "content": row.content,
                "tool_name": row.tool_name,
                "tool_data": sanitize_tool_data(row.tool_data),
                "created_at": serialize_utc_datetime(row.created_at),
            }
            for row in messages
        ],
        "pending_approval": (
            {
                "approval_id": pending.id,
                "status": pending.status,
                "preview": pending.snapshot.get("preview"),
                "expires_at": serialize_utc_datetime(pending.expires_at),
                "requires_second_approval": (
                    pending.additional_approval_id is not None
                ),
            }
            if pending
            else None
        ),
    }


@router.post("/conversations/{conversation_id}/messages")
def post_message(
    conversation_id: str,
    payload: ChatMessageRequest,
    auth: ChatAuth = Depends(get_chat_auth),
    db: Session = Depends(get_db),
    runtime: AgentRuntime = Depends(get_agent_runtime),
):
    _owned_conversation(db, conversation_id, auth.user.id)
    correlation_id = uuid4().hex

    async def stream():
        started_at = time.monotonic()
        terminal_sent = False

        def encode(event: str, data) -> str:
            return (
                f"event: {event}\n"
                f"data: {json.dumps(data.model_dump(mode='json', exclude_none=True), ensure_ascii=False)}\n\n"
            )

        try:
            async for event in runtime.stream_message(
                user_id=auth.user.id,
                conversation_id=conversation_id,
                bearer_token=auth.bearer_token,
                text=payload.content,
                correlation_id=correlation_id,
            ):
                validated = ChatEvent(
                    event=event["event"],
                    data=EVENT_DATA_MODELS[event["event"]].model_validate(
                        event.get("data", {})
                    ),
                )
                if validated.event == "done":
                    if terminal_sent:
                        logger.warning(
                            "Ignoring duplicate SSE terminal event; correlation_id=%s",
                            correlation_id,
                        )
                        continue
                    terminal_sent = True
                yield encode(validated.event, validated.data)
        except asyncio.CancelledError:
            logger.info(
                "Chat SSE client disconnected; correlation_id=%s "
                "elapsed_seconds=%.3f",
                correlation_id,
                time.monotonic() - started_at,
            )
            raise
        except GenieError as exc:
            if not terminal_sent:
                error = ChatEvent(
                    event="error",
                    data=EVENT_DATA_MODELS["error"](
                        code=exc.code,
                        message=exc.message,
                        correlation_id=correlation_id,
                        details=exc.details,
                    ),
                )
                yield encode(error.event, error.data)
                terminal_sent = True
                done = ChatEvent(
                    event="done",
                    data=EVENT_DATA_MODELS["done"](
                        correlation_id=correlation_id,
                        status="error",
                    ),
                )
                yield encode(done.event, done.data)
            else:
                logger.error(
                    "Chat stream failed after terminal event; correlation_id=%s "
                    "error_code=%s",
                    correlation_id,
                    exc.code,
                )
        except Exception as exc:
            logger.error(
                "Chat SSE stream failed; correlation_id=%s exception_type=%s",
                correlation_id,
                type(exc).__name__,
            )
            if not terminal_sent:
                error = ChatEvent(
                    event="error",
                    data=EVENT_DATA_MODELS["error"](
                        code="AGENT_INTERNAL_ERROR",
                        message="Genie could not complete this request.",
                        correlation_id=correlation_id,
                    ),
                )
                yield encode(error.event, error.data)
                terminal_sent = True
                done = ChatEvent(
                    event="done",
                    data=EVENT_DATA_MODELS["done"](
                        correlation_id=correlation_id,
                        status="error",
                    ),
                )
                yield encode(done.event, done.data)
            else:
                logger.error(
                    "Chat stream failed after terminal event; correlation_id=%s "
                    "exception_type=%s",
                    correlation_id,
                    type(exc).__name__,
                )
        finally:
            logger.info(
                "Chat SSE stream closed; correlation_id=%s terminal_sent=%s "
                "elapsed_seconds=%.3f",
                correlation_id,
                terminal_sent,
                time.monotonic() - started_at,
            )

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "X-Correlation-ID": correlation_id,
        },
    )


@router.post("/conversations/{conversation_id}/approve")
async def approve_order(
    conversation_id: str,
    payload: OrderApprovalRequest,
    auth: ChatAuth = Depends(get_chat_auth),
    db: Session = Depends(get_db),
):
    _owned_conversation(db, conversation_id, auth.user.id)
    try:
        result = await approve_pending_order(
            db,
            approval_id=payload.approval_id,
            user_id=auth.user.id,
            conversation_id=conversation_id,
            bearer_token=auth.bearer_token,
            approved=payload.approved,
            settings=get_settings(),
        )
    except GenieError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={
                "code": exc.code,
                "message": exc.message,
                "details": exc.details,
            },
        ) from exc
    if result.get("status") == "PLACED":
        return {
            **result,
            "event": "order_placed",
        }
    return result

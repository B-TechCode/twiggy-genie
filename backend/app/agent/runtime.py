from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import traceback
from collections.abc import AsyncIterator
from datetime import timedelta
from uuid import uuid4

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.agent.approval_service import approve_pending_order
from app.agent.approvals import create_pending_approval
from app.agent.cart_adapter import AuthenticatedCartAdapter
from app.agent.errors import GenieError
from app.agent.graph import build_genie_graph
from app.agent.intents import parse_approval_intent, parse_latest_order_intent
from app.agent.mcp_client import AuthenticatedMCPClient, sanitize_tool_data
from app.agent.presentation import (
    allergen_safety_note,
    enforce_allergen_language,
    format_placed_order,
    local_delivery_time,
    sanitize_assistant_response,
)
from app.agent.restrictions import extract_session_restrictions
from app.config import Settings, get_settings
from app.database import SessionLocal
from app.guardrails.safety import normalize_allergens
from app.models import ChatMessage, Conversation, Order, OrderApproval, Restaurant, User, UserProfile
from app.utils.datetime import utcnow


logger = logging.getLogger(__name__)
_SENSITIVE_CHAT_PATTERNS = (
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),
    re.compile(r"(?i)\b(?:GOOGLE_API_KEY|GEMINI_API_KEY)\s*=\s*\S+"),
)


def redact_sensitive_text(value: str) -> str:
    for pattern in _SENSITIVE_CHAT_PATTERNS:
        value = pattern.sub("[REDACTED]", value)
    return value


def _profile_context(profile: UserProfile | None) -> dict:
    if profile is None:
        return {
            "diet": None,
            "allergens": [],
            "default_budget": None,
        }
    return {
        "diet": profile.diet,
        "allergens": list(profile.allergens or []),
        "default_budget": (
            str(profile.default_budget)
            if profile.default_budget is not None
            else None
        ),
    }


def _history(rows: list[ChatMessage]) -> list[BaseMessage]:
    result: list[BaseMessage] = []
    for row in rows:
        if row.role == "user":
            result.append(HumanMessage(content=row.content))
        elif row.role == "assistant":
            result.append(AIMessage(content=row.content))
    return result


def _profile_json(profile: UserProfile | None) -> dict:
    if profile is None:
        return _profile_context(None)
    return {
        "diet": profile.diet,
        "allergens": list(profile.allergens or []),
        "default_budget": (
            str(profile.default_budget)
            if profile.default_budget is not None
            else None
        ),
        "delivery_address": profile.delivery_address,
        "city": profile.city,
        "latitude": str(profile.latitude) if profile.latitude is not None else None,
        "longitude": str(profile.longitude) if profile.longitude is not None else None,
    }


def _model(settings: Settings):
    if not settings.agent_enabled:
        raise GenieError(
            "AGENT_DISABLED",
            "The Genie agent is disabled. Enable it in the local environment to use chat.",
            503,
        )
    if not settings.google_api_key:
        raise GenieError(
            "MODEL_API_KEY_MISSING",
            "Configure GOOGLE_API_KEY in the local environment before enabling Gemini.",
            503,
        )
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        api_key=settings.google_api_key,
        retries=0,
        request_timeout=settings.agent_request_timeout,
        include_thoughts=False,
    )


class AgentRuntime:
    def __init__(
        self,
        *,
        model_override=None,
        settings_override: Settings | None = None,
    ) -> None:
        self._model_override = model_override
        self._settings = settings_override

    def _active_settings(self) -> Settings:
        return self._settings or get_settings()

    async def stream_message(
        self,
        *,
        user_id: int,
        conversation_id: str,
        bearer_token: str,
        text: str,
        correlation_id: str,
    ) -> AsyncIterator[dict]:
        settings = self._active_settings()
        queue: asyncio.Queue[dict | None] = asyncio.Queue(maxsize=100)
        stream_started_at = time.monotonic()
        terminal_event_emitted = False

        async def emit(event: dict) -> None:
            nonlocal terminal_event_emitted
            if terminal_event_emitted:
                logger.warning(
                    "Ignoring event after terminal SSE event; correlation_id=%s "
                    "event=%s",
                    correlation_id,
                    event.get("event"),
                )
                return
            if event.get("event") == "done":
                terminal_event_emitted = True
            await queue.put(event)

        async def produce() -> None:
            processing_token = uuid4().hex
            logger.info(
                "Genie stream processing started; correlation_id=%s",
                correlation_id,
            )
            try:
                context = self._load_and_lock(
                    user_id=user_id,
                    conversation_id=conversation_id,
                    processing_token=processing_token,
                    user_text=redact_sensitive_text(text),
                    settings=settings,
                )
                effective_allergens = normalize_allergens(
                    list(context["profile"].get("allergens") or [])
                    + list(context["session_restrictions"].get("allergens") or [])
                )

                async def finish_response(
                    response: str,
                    *,
                    clarification_required: bool = False,
                    verified_dishes: dict | None = None,
                    verified_restaurants: dict | None = None,
                ) -> None:
                    safe_response = enforce_allergen_language(
                        sanitize_assistant_response(response),
                        effective_allergens,
                    )
                    self._save_turn(
                        user_id=user_id,
                        conversation_id=conversation_id,
                        processing_token=processing_token,
                        assistant_text=safe_response,
                        verified_dishes=(
                            verified_dishes
                            if verified_dishes is not None
                            else context["conversation_state"].get(
                                "verified_dishes",
                                {},
                            )
                        ),
                        verified_restaurants=(
                            verified_restaurants
                            if verified_restaurants is not None
                            else context["conversation_state"].get(
                                "verified_restaurants",
                                {},
                            )
                        ),
                    )
                    if clarification_required:
                        await emit(
                            {
                                "event": "clarification_required",
                                "data": {"question": safe_response},
                            }
                        )
                    if safe_response:
                        await emit(
                            {
                                "event": "message_delta",
                                "data": {"delta": safe_response},
                            }
                        )
                    await emit(
                        {
                            "event": "done",
                            "data": {
                                "correlation_id": correlation_id,
                                "status": "completed",
                            },
                        }
                    )

                approval_intent = parse_approval_intent(
                    context["user_text"],
                    has_pending_approval=bool(
                        context.get("pending_approval_id")
                    ),
                    last_assistant_requested_approval=bool(
                        context.get("last_assistant_requested_approval")
                    ),
                )
                if approval_intent == "approve" and not context.get(
                    "pending_approval_id"
                ):
                    await finish_response(
                        "There is no current checkout preview to approve. "
                        "Ask me to preview your cart before confirming an order."
                    )
                    return

                if approval_intent and context.get("pending_approval_id"):
                    with SessionLocal() as db:
                        result = await approve_pending_order(
                            db,
                            approval_id=context["pending_approval_id"],
                            user_id=user_id,
                            conversation_id=conversation_id,
                            bearer_token=bearer_token,
                            approved=approval_intent == "approve",
                            settings=settings,
                            trace_event=emit,
                            correlation_id=correlation_id,
                        )
                    if result["status"] == "REJECTED":
                        await finish_response(
                            "Okay. I did not place the order, and your cart is unchanged."
                        )
                        return
                    if result["status"] == "WAITING_SECOND_APPROVAL":
                        preview = dict(result["preview"])
                        preview["approval_id"] = result["approval_id"]
                        preview["requires_second_approval"] = True
                        await emit(
                            {
                                "event": "approval_required",
                                "data": preview,
                            }
                        )
                        amount = preview.get("total", "the order total")
                        await finish_response(
                            f"Your first approval is recorded. The total is ₹{amount}; "
                            "because it exceeds ₹2,000, a separate second confirmation "
                            "is required. Reply “confirm and place my order” to continue."
                        )
                        return
                    if result["status"] == "UNKNOWN":
                        raise GenieError(
                            "ORDER_OUTCOME_UNKNOWN",
                            result.get(
                                "message",
                                "The placement result is uncertain and will not be retried automatically.",
                            ),
                            409,
                        )
                    if result["status"] == "PLACED":
                        order = result["order"]
                        await emit(
                            {
                                "event": "order_placed",
                                "data": {
                                    "order": order,
                                    "reconciled": bool(result.get("reconciled")),
                                },
                            }
                        )
                        await finish_response(format_placed_order(order))
                        return

                order_intent = parse_latest_order_intent(context["user_text"])
                if order_intent:
                    order_id = self._latest_order_id(user_id)
                    if order_id is None:
                        await finish_response(
                            "I could not find an order on your account to "
                            f"{order_intent}. No order was accessed or changed."
                        )
                        return
                    tool_name = (
                        "track_order" if order_intent == "track" else "cancel_order"
                    )
                    async with AuthenticatedMCPClient(
                        settings.mcp_server_url,
                        bearer_token,
                        settings.agent_request_timeout,
                        in_process=settings.mcp_in_process,
                        correlation_id=correlation_id,
                    ) as client:
                        result = await self._traced_order_action(
                            client=client,
                            tool_name=tool_name,
                            order_id=order_id,
                            emit=emit,
                            correlation_id=correlation_id,
                        )
                    self._record_last_order(
                        user_id=user_id,
                        conversation_id=conversation_id,
                        order_id=order_id,
                    )
                    if order_intent == "cancel":
                        status = result.get("status", "unknown")
                        response = (
                            f"Your latest order #{order_id} was cancelled."
                            if status == "CANCELLED"
                            else f"I could not cancel order #{order_id}; its current status is {status}."
                        )
                    else:
                        response = self._format_order_tracking(
                            result,
                            city=context["profile"].get("city"),
                        )
                    await finish_response(response)
                    return

                model = self._model_override or _model(settings)
                async with AuthenticatedMCPClient(
                    settings.mcp_server_url,
                    bearer_token,
                    settings.agent_request_timeout,
                    in_process=settings.mcp_in_process,
                    correlation_id=correlation_id,
                ) as client:
                    cart_adapter = AuthenticatedCartAdapter(
                        settings.mcp_server_url,
                        bearer_token,
                        settings.agent_request_timeout,
                        in_process=settings.mcp_in_process,
                    )

                    async def on_preview(preview: dict, cart: dict) -> dict:
                        prepared_preview = dict(preview)
                        with SessionLocal() as db:
                            conversation = self._owned_conversation(
                                db,
                                conversation_id=conversation_id,
                                user_id=user_id,
                            )
                            user = db.get(User, user_id)
                            if user is None:
                                raise GenieError(
                                    "AUTHENTICATION_REQUIRED",
                                    "The authenticated user is no longer available.",
                                    401,
                                )
                            restaurant_ids = {
                                str(item.get("restaurant_id"))
                                for item in prepared_preview.get("items", [])
                                if item.get("restaurant_id")
                            }
                            restaurant_names = {
                                row.id: row.name
                                for row in db.scalars(
                                    select(Restaurant).where(
                                        Restaurant.id.in_(restaurant_ids)
                                    )
                                )
                            } if restaurant_ids else {}
                            for item in prepared_preview.get("items", []):
                                restaurant_id = str(item.get("restaurant_id", ""))
                                item["restaurant_name"] = restaurant_names.get(
                                    restaurant_id,
                                    "Restaurant",
                                )
                            prepared_preview["estimated_delivery_at_local"] = (
                                local_delivery_time(
                                    prepared_preview.get("estimated_delivery_at"),
                                    context["profile"].get("city"),
                                )
                            )
                            prepared_preview["allergen_note"] = allergen_safety_note(
                                effective_allergens
                            )
                            approval, public_preview = create_pending_approval(
                                db,
                                user=user,
                                conversation=conversation,
                                preview=prepared_preview,
                                cart=cart,
                            )
                            state = dict(conversation.state or {})
                            state["pending_approval_id"] = approval.id
                            conversation.state = state
                            db.commit()
                            return public_preview

                    async def on_tool_result(
                        name: str,
                        call_id: str,
                        data: dict,
                    ) -> None:
                        with SessionLocal() as db:
                            conversation = self._owned_conversation(
                                db,
                                conversation_id=conversation_id,
                                user_id=user_id,
                            )
                            db.add(
                                ChatMessage(
                                    conversation_id=conversation.id,
                                    user_id=user_id,
                                    role="tool",
                                    content=json.dumps(
                                        data,
                                        ensure_ascii=False,
                                        default=str,
                                    ),
                                    tool_name=name,
                                    tool_call_id=call_id,
                                    tool_data=data,
                                )
                            )
                            db.commit()

                    run = build_genie_graph(
                        model=model,
                        mcp_client=client,
                        cart_adapter=cart_adapter,
                        profile=context["profile"],
                        session_restrictions=context["session_restrictions"],
                        conversation_state=context["conversation_state"],
                        user_message=context["user_text"],
                        history=context["history"],
                        request_timeout=settings.agent_request_timeout,
                        total_timeout=settings.agent_total_timeout,
                        llm_max_retries=settings.agent_llm_max_retries,
                        retry_base_delay=settings.agent_retry_base_delay,
                        retry_max_delay=settings.agent_retry_max_delay,
                        correlation_id=correlation_id,
                        max_iterations=settings.agent_max_iterations,
                        max_tool_calls=settings.agent_max_tool_calls,
                        emit=emit,
                        on_preview=on_preview,
                        on_tool_result=on_tool_result,
                    )
                    result = await run()
                    await finish_response(
                        result["response"],
                        clarification_required=result.get(
                            "clarification_required",
                            False,
                        ),
                        verified_dishes=result.get("verified_dishes", {}),
                        verified_restaurants=result.get(
                            "verified_restaurants",
                            {},
                        ),
                    )
            except GenieError as exc:
                await emit(
                    {
                        "event": "error",
                        "data": {
                            "code": exc.code,
                            "message": exc.message,
                            "correlation_id": correlation_id,
                            "details": exc.details,
                        },
                    }
                )
                await emit(
                    {
                        "event": "done",
                        "data": {
                            "correlation_id": correlation_id,
                            "status": "error",
                        },
                    }
                )
            except Exception as exc:
                frames = traceback.extract_tb(exc.__traceback__)
                failure_location = " > ".join(
                    f"{frame.filename.rsplit('/', 1)[-1].rsplit(chr(92), 1)[-1]}:"
                    f"{frame.name}:{frame.lineno}"
                    for frame in frames[-6:]
                )
                logger.error(
                    "Genie request failed; correlation_id=%s exception_type=%s "
                    "failure_location=%s",
                    correlation_id,
                    type(exc).__name__,
                    failure_location,
                )
                await emit(
                    {
                        "event": "error",
                        "data": {
                            "code": "AGENT_INTERNAL_ERROR",
                            "message": "Genie could not complete this request.",
                            "correlation_id": correlation_id,
                        },
                    }
                )
                await emit(
                    {
                        "event": "done",
                        "data": {
                            "correlation_id": correlation_id,
                            "status": "error",
                        },
                    }
                )
            finally:
                task = asyncio.current_task()
                was_cancelled = task is not None and task.cancelling() > 0
                try:
                    self._release_lock(
                        user_id=user_id,
                        conversation_id=conversation_id,
                        processing_token=processing_token,
                    )
                except Exception as exc:
                    logger.error(
                        "Could not release Genie conversation lock; correlation_id=%s exception_type=%s",
                        correlation_id,
                        type(exc).__name__,
                    )
                if not was_cancelled:
                    await queue.put(None)
                logger.info(
                    "Genie stream processing ended; correlation_id=%s "
                    "cancelled=%s elapsed_seconds=%.3f",
                    correlation_id,
                    was_cancelled,
                    time.monotonic() - stream_started_at,
                )

        producer = asyncio.create_task(produce())
        yield {
            "event": "message_start",
            "data": {
                "conversation_id": conversation_id,
                "correlation_id": correlation_id,
            },
        }
        consumer_completed = False
        try:
            while True:
                event = await queue.get()
                if event is None:
                    consumer_completed = True
                    break
                yield event
            await producer
        finally:
            if not producer.done():
                logger.info(
                    "Genie SSE consumer ended before producer; cancelling; "
                    "correlation_id=%s",
                    correlation_id,
                )
                producer.cancel()
                await asyncio.gather(producer, return_exceptions=True)
            logger.info(
                "Genie SSE stream closed; correlation_id=%s completed=%s "
                "elapsed_seconds=%.3f",
                correlation_id,
                consumer_completed,
                time.monotonic() - stream_started_at,
            )

    def _load_and_lock(
        self,
        *,
        user_id: int,
        conversation_id: str,
        processing_token: str,
        user_text: str,
        settings: Settings,
    ) -> dict:
        now = utcnow()
        lock_seconds = (
            settings.agent_max_iterations + settings.agent_max_tool_calls + 2
        ) * settings.agent_request_timeout + 30
        with SessionLocal() as db:
            conversation = self._owned_conversation(
                db,
                conversation_id=conversation_id,
                user_id=user_id,
            )
            locked = db.execute(
                update(Conversation)
                .where(
                    Conversation.id == conversation_id,
                    Conversation.user_id == user_id,
                    or_(
                        Conversation.processing_expires_at.is_(None),
                        Conversation.processing_expires_at < now,
                    ),
                )
                .values(
                    processing_token=processing_token,
                    processing_expires_at=now + timedelta(seconds=lock_seconds),
                )
            )
            if locked.rowcount != 1:
                db.rollback()
                raise GenieError(
                    "CONVERSATION_BUSY",
                    "Another message is being processed for this conversation.",
                    409,
                )
            db.add(
                ChatMessage(
                    conversation_id=conversation.id,
                    user_id=user_id,
                    role="user",
                    content=user_text,
                )
            )
            conversation.title = conversation.title or user_text[:160]
            state = dict(conversation.state or {})
            session_restrictions = extract_session_restrictions(
                user_text,
                dict(state.get("session_restrictions") or {}),
            )
            state["session_restrictions"] = session_restrictions
            conversation.state = state
            conversation.version += 1
            db.commit()

            rows = list(
                db.scalars(
                    select(ChatMessage)
                    .where(
                        ChatMessage.conversation_id == conversation_id,
                        ChatMessage.user_id == user_id,
                        ChatMessage.role.in_(("user", "assistant")),
                    )
                    .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
                    .limit(20)
                )
            )
            rows.reverse()
            last_assistant = next(
                (
                    row
                    for row in reversed(rows[:-1])
                    if row.role == "assistant"
                ),
                None,
            )
            pending_approval = db.scalar(
                select(OrderApproval)
                .where(
                    OrderApproval.conversation_id == conversation_id,
                    OrderApproval.user_id == user_id,
                    OrderApproval.status.in_(
                        ("WAITING_APPROVAL", "WAITING_SECOND_APPROVAL")
                    ),
                )
                .order_by(OrderApproval.created_at.desc())
            )
            pending_id = pending_approval.id if pending_approval else None
            return {
                "user_text": user_text,
                "history": _history(rows[:-1]),
                "last_assistant_content": (
                    last_assistant.content if last_assistant else ""
                ),
                "pending_approval_id": pending_id,
                "last_assistant_requested_approval": bool(
                    pending_id
                    and state.get("pending_approval_id") == pending_id
                    and last_assistant
                    and "Reply “confirm and place my order”"
                    in last_assistant.content
                ),
                "profile": _profile_json(
                    db.scalar(
                        select(UserProfile).where(UserProfile.user_id == user_id)
                    )
                ),
                "session_restrictions": session_restrictions,
                "conversation_state": state,
            }

    @staticmethod
    def _latest_order_id(user_id: int) -> int | None:
        with SessionLocal() as db:
            return db.scalar(
                select(Order.id)
                .where(Order.user_id == user_id)
                .order_by(Order.created_at.desc(), Order.id.desc())
                .limit(1)
            )

    @staticmethod
    async def _traced_order_action(
        *,
        client: AuthenticatedMCPClient,
        tool_name: str,
        order_id: int,
        emit,
        correlation_id: str,
    ) -> dict:
        call_id = uuid4().hex
        started = asyncio.get_running_loop().time()
        arguments = {"order_id": order_id}
        await emit(
            {
                "event": "tool_call_started",
                "data": {
                    "tool": tool_name,
                    "call_id": call_id,
                    "arguments": arguments,
                },
            }
        )
        try:
            result = await client.call_tool(tool_name, arguments)
        except GenieError as exc:
            error = {"code": exc.code, "message": exc.message}
            if exc.details:
                error["details"] = exc.details
            await emit(
                {
                    "event": "tool_call_failed",
                    "data": {
                        "tool": tool_name,
                        "call_id": call_id,
                        "error": error,
                        "latency_ms": round(
                            (asyncio.get_running_loop().time() - started) * 1000,
                            2,
                        ),
                    },
                }
            )
            raise
        except Exception as exc:
            logger.error(
                "Genie order tool failed; correlation_id=%s tool=%s exception_type=%s",
                correlation_id,
                tool_name,
                type(exc).__name__,
            )
            await emit(
                {
                    "event": "tool_call_failed",
                    "data": {
                        "tool": tool_name,
                        "call_id": call_id,
                        "error": {
                            "code": "TOOL_FAILED",
                            "message": "The operation could not be completed.",
                        },
                        "latency_ms": round(
                            (asyncio.get_running_loop().time() - started) * 1000,
                            2,
                        ),
                    },
                }
            )
            raise
        safe_result = sanitize_tool_data(result)
        await emit(
            {
                "event": "tool_call_completed",
                "data": {
                    "tool": tool_name,
                    "call_id": call_id,
                    "result": safe_result,
                    "latency_ms": round(
                        (asyncio.get_running_loop().time() - started) * 1000,
                        2,
                    ),
                },
            }
        )
        return result

    @staticmethod
    def _record_last_order(
        *,
        user_id: int,
        conversation_id: str,
        order_id: int,
    ) -> None:
        with SessionLocal() as db:
            conversation = AgentRuntime._owned_conversation(
                db,
                conversation_id=conversation_id,
                user_id=user_id,
            )
            state = dict(conversation.state or {})
            state["last_order_id"] = order_id
            conversation.state = state
            db.commit()

    @staticmethod
    def _format_order_tracking(order: dict, *, city: str | None) -> str:
        order_id = order.get("id")
        status = order.get("status", "unknown")
        response = f"Your latest order #{order_id} is currently {status}."
        delivery_time = local_delivery_time(
            order.get("expected_delivery_at"),
            city,
        )
        if delivery_time:
            response += f" Estimated delivery time: {delivery_time}."
        elif order.get("expected_delivery_at"):
            response += (
                f" The recorded delivery time is {order['expected_delivery_at']} UTC."
            )
        return response

    @staticmethod
    def _owned_conversation(
        db: Session,
        *,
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
            raise GenieError(
                "CONVERSATION_NOT_FOUND",
                "Conversation not found.",
                404,
            )
        return conversation

    def _save_turn(
        self,
        *,
        user_id: int,
        conversation_id: str,
        processing_token: str,
        assistant_text: str,
        verified_dishes: dict,
        verified_restaurants: dict,
    ) -> None:
        with SessionLocal() as db:
            conversation = self._owned_conversation(
                db,
                conversation_id=conversation_id,
                user_id=user_id,
            )
            if conversation.processing_token != processing_token:
                raise GenieError(
                    "CONVERSATION_LOCK_LOST",
                    "Conversation processing expired. Please retry.",
                    409,
                )
            if assistant_text:
                db.add(
                    ChatMessage(
                        conversation_id=conversation.id,
                        user_id=user_id,
                        role="assistant",
                        content=assistant_text,
                    )
                )
            state = dict(conversation.state or {})
            state["verified_dishes"] = dict(list(verified_dishes.items())[-200:])
            state["verified_restaurants"] = dict(
                list(verified_restaurants.items())[-100:]
            )
            conversation.state = state
            conversation.version += 1
            db.commit()

    @staticmethod
    def _release_lock(
        *,
        user_id: int,
        conversation_id: str,
        processing_token: str,
    ) -> None:
        with SessionLocal() as db:
            db.execute(
                update(Conversation)
                .where(
                    Conversation.id == conversation_id,
                    Conversation.user_id == user_id,
                    Conversation.processing_token == processing_token,
                )
                .values(
                    processing_token=None,
                    processing_expires_at=None,
                    updated_at=utcnow(),
                )
            )
            db.commit()

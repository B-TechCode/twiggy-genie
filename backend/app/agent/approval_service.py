from __future__ import annotations

import logging
import time
from datetime import timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.agent.approvals import (
    clear_pending_approval,
    current_snapshot_hash,
    get_owned_approval,
    invalidate_approval,
    mark_approval_expired,
    order_for_idempotency_key,
    record_placed_order,
)
from app.agent.errors import GenieError, MCPClientError
from app.agent.mcp_client import AuthenticatedMCPClient, sanitize_tool_data
from app.config import Settings
from app.models import OrderApproval
from app.utils.datetime import utcnow

logger = logging.getLogger(__name__)


async def _traced_action(
    action,
    *,
    tool: str,
    arguments: dict[str, Any],
    trace_event,
    correlation_id: str | None,
) -> dict[str, Any]:
    call_id = uuid4().hex
    started = time.perf_counter()
    if trace_event is not None:
        await trace_event(
            {
                "event": "tool_call_started",
                "data": {
                    "tool": tool,
                    "call_id": call_id,
                    "arguments": sanitize_tool_data(arguments),
                },
            }
        )
    try:
        result = await action()
    except GenieError as exc:
        if trace_event is not None:
            await trace_event(
                {
                    "event": "tool_call_failed",
                    "data": {
                        "tool": tool,
                        "call_id": call_id,
                        "error": {
                            "code": exc.code,
                            "message": exc.message,
                            "details": exc.details,
                        },
                        "latency_ms": round(
                            (time.perf_counter() - started) * 1000,
                            2,
                        ),
                    },
                }
            )
        raise
    except Exception as exc:
            logger.error(
                "Genie approval tool failed; correlation_id=%s tool=%s exception_type=%s",
                correlation_id,
                tool,
                type(exc).__name__,
            )
            if trace_event is not None:
                await trace_event(
                    {
                        "event": "tool_call_failed",
                        "data": {
                            "tool": tool,
                            "call_id": call_id,
                            "error": {
                                "code": "TOOL_FAILED",
                                "message": "The operation could not be completed.",
                            },
                            "latency_ms": round(
                                (time.perf_counter() - started) * 1000,
                                2,
                            ),
                        },
                    }
                )
            raise
    if trace_event is not None:
        await trace_event(
            {
                "event": "tool_call_completed",
                "data": {
                    "tool": tool,
                    "call_id": call_id,
                    "result": sanitize_tool_data(result),
                    "latency_ms": round(
                        (time.perf_counter() - started) * 1000,
                        2,
                    ),
                },
            }
        )
    return result


def _is_expired(value) -> bool:
    expiry = value
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    else:
        expiry = expiry.astimezone(timezone.utc)
    return expiry <= utcnow()


def _set_status(
    db: Session,
    approval: OrderApproval,
    *,
    expected: str,
    status: str,
    approved_column: str | None = None,
) -> None:
    values: dict[str, Any] = {"status": status, "updated_at": utcnow()}
    if approved_column is not None:
        values[approved_column] = utcnow()
    result = db.execute(
        update(OrderApproval)
        .where(
            OrderApproval.id == approval.id,
            OrderApproval.user_id == approval.user_id,
            OrderApproval.conversation_id == approval.conversation_id,
            OrderApproval.status == expected,
        )
        .values(**values)
    )
    if result.rowcount != 1:
        db.rollback()
        raise GenieError(
            "APPROVAL_REPLAYED",
            "This approval action was already used or is no longer available.",
            409,
        )
    db.commit()
    db.refresh(approval)


async def approve_pending_order(
    db: Session,
    *,
    approval_id: str,
    user_id: int,
    conversation_id: str,
    bearer_token: str,
    approved: bool,
    settings: Settings,
    trace_event=None,
    correlation_id: str | None = None,
) -> dict[str, Any]:
    approval = get_owned_approval(
        db,
        approval_id=approval_id,
        user_id=user_id,
        conversation_id=conversation_id,
    )
    if approval.status == "PLACED":
        raise GenieError(
            "APPROVAL_REPLAYED",
            "This preview has already been placed.",
            409,
        )
    if approval.status == "UNKNOWN":
        order = order_for_idempotency_key(
            db,
            user_id=user_id,
            idempotency_key=approval.idempotency_key,
        )
        if order is None:
            raise GenieError(
                "ORDER_OUTCOME_UNKNOWN",
                "The placement result is still being reconciled. It will not be retried automatically.",
                409,
            )
        approval.order_id = order.id
        approval.status = "PLACED"
        db.commit()
        record_placed_order(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
            approval_id=approval.id,
            order_id=order.id,
        )
        async with AuthenticatedMCPClient(
            settings.mcp_server_url,
            bearer_token,
            settings.agent_request_timeout,
            in_process=settings.mcp_in_process,
            correlation_id=correlation_id,
        ) as client:
            tracked = await _traced_action(
                lambda: client.call_tool("track_order", {"order_id": order.id}),
                tool="track_order",
                arguments={"order_id": order.id},
                trace_event=trace_event,
                correlation_id=correlation_id,
            )
        return {
            "status": "PLACED",
            "order": sanitize_tool_data(tracked),
            "reconciled": True,
        }
    if approval.status not in {"WAITING_APPROVAL", "WAITING_SECOND_APPROVAL"}:
        raise GenieError(
            "APPROVAL_NOT_PENDING",
            "This preview is no longer awaiting approval.",
            409,
        )
    if _is_expired(approval.expires_at):
        mark_approval_expired(db, approval)
        clear_pending_approval(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
            approval_id=approval.id,
        )
        raise GenieError(
            "APPROVAL_EXPIRED",
            "The preview expired. Request a fresh preview before approving.",
            410,
        )
    if not approved:
        _set_status(
            db,
            approval,
            expected=approval.status,
            status="REJECTED",
        )
        clear_pending_approval(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
            approval_id=approval.id,
        )
        return {"status": "REJECTED", "approval_id": approval.id}

    async with AuthenticatedMCPClient(
        settings.mcp_server_url,
        bearer_token,
        settings.agent_request_timeout,
        in_process=settings.mcp_in_process,
        correlation_id=correlation_id,
    ) as client:
        current_cart = await _traced_action(
            lambda: client.call_tool("view_cart", {}),
            tool="view_cart",
            arguments={},
            trace_event=trace_event,
            correlation_id=correlation_id,
        )
        current_hash = current_snapshot_hash(
            db,
            user_id=user_id,
            cart=current_cart,
        )
        if current_hash != approval.snapshot_hash:
            invalidate_approval(db, approval)
            clear_pending_approval(
                db,
                conversation_id=conversation_id,
                user_id=user_id,
                approval_id=approval.id,
            )
            raise GenieError(
                "APPROVAL_INVALIDATED",
                "The cart or delivery restrictions changed. Request a fresh preview.",
                409,
            )

        if approval.status == "WAITING_APPROVAL" and approval.additional_approval_id:
            _set_status(
                db,
                approval,
                expected="WAITING_APPROVAL",
                status="WAITING_SECOND_APPROVAL",
                approved_column="first_approved_at",
            )
            return {
                "status": "WAITING_SECOND_APPROVAL",
                "approval_id": approval.id,
                "message": (
                    "This order is above ₹2,000. Review the same preview and approve "
                    "again in a separate action to continue."
                ),
                "preview": approval.snapshot["preview"],
            }

        expected_status = approval.status
        approved_column = (
            "second_approved_at"
            if expected_status == "WAITING_SECOND_APPROVAL"
            else "first_approved_at"
        )
        _set_status(
            db,
            approval,
            expected=expected_status,
            status="PLACING",
            approved_column=approved_column,
        )
        try:
            result = await _traced_action(
                lambda: client.place_order_for_approval(
                    approval,
                    user_id=user_id,
                    conversation_id=conversation_id,
                ),
                tool="place_order",
                arguments={},
                trace_event=trace_event,
                correlation_id=correlation_id,
            )
        except MCPClientError as exc:
            if exc.code == "ORDER_OUTCOME_UNKNOWN" or exc.status_code >= 500:
                approval.status = "UNKNOWN"
                db.commit()
                order = order_for_idempotency_key(
                    db,
                    user_id=user_id,
                    idempotency_key=approval.idempotency_key,
                )
                if order is not None:
                    approval.status = "PLACED"
                    approval.order_id = order.id
                    db.commit()
                    record_placed_order(
                        db,
                        conversation_id=conversation_id,
                        user_id=user_id,
                        approval_id=approval.id,
                        order_id=order.id,
                    )
                    tracked = await _traced_action(
                        lambda: client.call_tool(
                            "track_order",
                            {"order_id": order.id},
                        ),
                        tool="track_order",
                        arguments={"order_id": order.id},
                        trace_event=trace_event,
                        correlation_id=correlation_id,
                    )
                    return {
                        "status": "PLACED",
                        "order": sanitize_tool_data(tracked),
                        "reconciled": True,
                    }
                return {
                    "status": "UNKNOWN",
                    "approval_id": approval.id,
                    "message": (
                        "The placement result is uncertain. It was not retried; "
                        "the server will reconcile the idempotency record."
                    ),
                }
            approval.status = "INVALIDATED"
            db.commit()
            clear_pending_approval(
                db,
                conversation_id=conversation_id,
                user_id=user_id,
                approval_id=approval.id,
            )
            raise GenieError(
                "ORDER_NOT_PLACED",
                "The order was not placed. Review the cart and request a new preview.",
                exc.status_code,
            ) from exc

        order_id = result.get("id")
        if not isinstance(order_id, int):
            approval.status = "UNKNOWN"
            db.commit()
            raise GenieError(
                "ORDER_OUTCOME_UNKNOWN",
                "The placement response was incomplete. The order will be reconciled before any retry.",
                502,
            )
        approval.status = "PLACED"
        approval.order_id = order_id
        db.commit()
        record_placed_order(
            db,
            conversation_id=conversation_id,
            user_id=user_id,
            approval_id=approval.id,
            order_id=order_id,
        )
        return {
            "status": "PLACED",
            "order": sanitize_tool_data(result),
            "reconciled": False,
        }

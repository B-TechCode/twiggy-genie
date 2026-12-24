from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.agent.errors import GenieError
from app.agent.mcp_client import sanitize_tool_data
from app.models import Conversation, Order, OrderApproval, User, UserProfile
from app.utils.datetime import utcnow


ACTIVE_APPROVAL_STATES = {"WAITING_APPROVAL", "WAITING_SECOND_APPROVAL"}


def _decimal_text(value: Any) -> str:
    return format(Decimal(str(value)).normalize(), "f")


def _json_safe(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return _utc(value).isoformat()
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _profile_snapshot(profile: UserProfile | None) -> dict:
    if profile is None:
        raise GenieError(
            "PROFILE_REQUIRED",
            "Complete your delivery profile before requesting an order preview.",
            422,
        )
    return {
        "diet": profile.diet,
        "allergens": sorted(profile.allergens or []),
        "delivery_address": profile.delivery_address,
        "city": profile.city,
        "latitude": (
            _decimal_text(profile.latitude) if profile.latitude is not None else None
        ),
        "longitude": (
            _decimal_text(profile.longitude) if profile.longitude is not None else None
        ),
        "default_budget": (
            _decimal_text(profile.default_budget)
            if profile.default_budget is not None
            else None
        ),
    }


def _cart_snapshot(cart: dict) -> dict:
    items = [
        {
            "dish_id": item["dish_id"],
            "restaurant_id": item.get("restaurant_id"),
            "quantity": int(item["quantity"]),
            "unit_price": _decimal_text(item["unit_price"]),
            "line_total": _decimal_text(item["line_total"]),
        }
        for item in cart.get("items", [])
    ]
    return {
        "version": int(cart["version"]),
        "items": sorted(items, key=lambda item: item["dish_id"]),
        "total": _decimal_text(cart["total"]),
    }


def _snapshot_hash(cart: dict, profile: dict) -> str:
    payload = {"cart": _cart_snapshot(cart), "profile": profile}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _preview_expiration(preview: dict) -> datetime:
    raw = preview.get("confirmation_expires_at")
    if not isinstance(raw, str):
        raise GenieError(
            "INVALID_PREVIEW",
            "The commerce service returned an invalid preview expiration.",
        )
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise GenieError(
            "INVALID_PREVIEW",
            "The commerce service returned an invalid preview expiration.",
        ) from exc
    return _utc(parsed)


def create_pending_approval(
    db: Session,
    *,
    user: User,
    conversation: Conversation,
    preview: dict,
    cart: dict,
) -> tuple[OrderApproval, dict]:
    confirmation_id = preview.get("confirmation_id")
    if not isinstance(confirmation_id, str) or not confirmation_id:
        raise GenieError("INVALID_PREVIEW", "The order preview was invalid.")
    if conversation.user_id != user.id:
        raise GenieError("CONVERSATION_FORBIDDEN", "Conversation not found.", 404)
    profile = db.scalar(
        select(UserProfile).where(UserProfile.user_id == user.id)
    )
    profile_snapshot = _profile_snapshot(profile)
    expiry = _preview_expiration(preview)
    if expiry <= utcnow():
        raise GenieError("PREVIEW_EXPIRED", "The order preview has expired.", 410)

    snapshot = {
        "cart": _cart_snapshot(cart),
        "profile": profile_snapshot,
        "preview": sanitize_tool_data(preview),
    }
    digest = _snapshot_hash(cart, profile_snapshot)
    for existing in db.scalars(
        select(OrderApproval).where(
            OrderApproval.conversation_id == conversation.id,
            OrderApproval.user_id == user.id,
            OrderApproval.status.in_(ACTIVE_APPROVAL_STATES),
        )
    ):
        existing.status = "INVALIDATED"

    approval_id = uuid4().hex
    approval = OrderApproval(
        id=approval_id,
        conversation_id=conversation.id,
        user_id=user.id,
        status="WAITING_APPROVAL",
        confirmation_id=confirmation_id,
        additional_approval_id=preview.get("additional_approval_id"),
        cart_version=int(cart["version"]),
        snapshot_hash=digest,
        snapshot=_json_safe(snapshot),
        amount=Decimal(str(preview["total"])),
        expires_at=expiry,
        idempotency_key=f"genie-{uuid4().hex}",
    )
    db.add(approval)
    db.commit()
    db.refresh(approval)

    public_preview = sanitize_tool_data(preview)
    public_preview.update(
        {
            "approval_id": approval.id,
            "requires_second_approval": approval.additional_approval_id is not None,
        }
    )
    return approval, _json_safe(public_preview)


def get_owned_approval(
    db: Session,
    *,
    approval_id: str,
    user_id: int,
    conversation_id: str,
) -> OrderApproval:
    approval = db.scalar(
        select(OrderApproval).where(
            OrderApproval.id == approval_id,
            OrderApproval.user_id == user_id,
            OrderApproval.conversation_id == conversation_id,
        )
    )
    if approval is None:
        raise GenieError("APPROVAL_NOT_FOUND", "Approval not found.", 404)
    return approval


def clear_pending_approval(
    db: Session,
    *,
    conversation_id: str,
    user_id: int,
    approval_id: str,
) -> None:
    conversation = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
        )
    )
    if conversation is None:
        return
    state = dict(conversation.state or {})
    if state.get("pending_approval_id") == approval_id:
        state.pop("pending_approval_id", None)
        conversation.state = state
        db.commit()


def record_placed_order(
    db: Session,
    *,
    conversation_id: str,
    user_id: int,
    approval_id: str,
    order_id: int,
) -> None:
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
    state = dict(conversation.state or {})
    if state.get("pending_approval_id") == approval_id:
        state.pop("pending_approval_id", None)
    state["last_order_id"] = order_id
    conversation.state = state
    db.commit()


def current_snapshot_hash(
    db: Session,
    *,
    user_id: int,
    cart: dict,
) -> str:
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user_id))
    return _snapshot_hash(cart, _profile_snapshot(profile))


def invalidate_approval(db: Session, approval: OrderApproval) -> None:
    db.execute(
        update(OrderApproval)
        .where(
            OrderApproval.id == approval.id,
            OrderApproval.status.in_(ACTIVE_APPROVAL_STATES),
        )
        .values(status="INVALIDATED", updated_at=utcnow())
    )
    db.commit()


def mark_approval_expired(db: Session, approval: OrderApproval) -> None:
    db.execute(
        update(OrderApproval)
        .where(
            OrderApproval.id == approval.id,
            OrderApproval.status.in_(ACTIVE_APPROVAL_STATES),
        )
        .values(status="EXPIRED", updated_at=utcnow())
    )
    db.commit()


def order_for_idempotency_key(
    db: Session,
    *,
    user_id: int,
    idempotency_key: str,
) -> Order | None:
    return db.scalar(
        select(Order).where(
            Order.user_id == user_id,
            Order.idempotency_key == idempotency_key,
        )
    )

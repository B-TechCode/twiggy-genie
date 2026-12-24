from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from typing import Any

from app.guardrails.safety import normalize_allergens
from app.utils.delivery import CITY_CENTERS


_UNSUPPORTED_ALLERGY_CLAIMS = (
    re.compile(
        r"\b(?:[a-z][a-z -]*[- ]free|"
        r"(?:peanuts?|tree nuts?|dairy|shellfish|gluten)[ -]safe)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:safe|suitable|complies with|meets)\b[^\n.!?]{0,100}"
        r"\b(?:allerg(?:y|ies|en|ens)|cross[- ]?contact)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:allerg(?:y|ies|en|ens))\b[^\n.!?]{0,80}\b(?:safe|suitable)\b",
        re.IGNORECASE,
    ),
)
_ALLERGY_CONTEXT = re.compile(
    r"\b(?:allergen|allergy|allergic|cross[- ]?contact)\b|"
    r"\b(?:peanuts?|tree nuts?|dairy|shellfish|gluten)[ -](?:free|safe)\b",
    re.IGNORECASE,
)
_ALLERGEN_LABELS = {
    "peanut": "peanuts",
    "tree_nut": "tree nuts",
    "dairy": "dairy",
    "shellfish": "shellfish",
    "gluten": "gluten",
}
_URL = re.compile(r"https?://\S+", re.IGNORECASE)
_APPROVAL_REFERENCE = re.compile(
    r"\b(?:approval|confirmation)\s+(?:id|token|code)\s*[:#]?\s*"
    r"[A-Za-z0-9_-]{16,}",
    re.IGNORECASE,
)
_OPAQUE_CREDENTIAL = re.compile(r"\b(?:[a-f0-9]{32,}|[A-Za-z0-9_-]{43})\b", re.IGNORECASE)


def allergen_safety_note(allergens: list[str] | tuple[str, ...]) -> str | None:
    normalized = normalize_allergens(list(allergens))
    if not normalized:
        return None
    labels = [_ALLERGEN_LABELS.get(item, item.replace("_", " ")) for item in normalized]
    listed = ", ".join(labels)
    return (
        f"I use the catalogue's declared allergen data to filter for {listed}. "
        "Cross-contact information is unavailable."
    )


def enforce_allergen_language(
    text: str,
    allergens: list[str] | tuple[str, ...],
) -> str:
    note = allergen_safety_note(allergens)
    if not note:
        return text

    sentences = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
    safe_sentences = [
        sentence
        for sentence in sentences
        if sentence
        and not _ALLERGY_CONTEXT.search(sentence)
        and not any(pattern.search(sentence) for pattern in _UNSUPPORTED_ALLERGY_CLAIMS)
    ]
    response = " ".join(safe_sentences).strip()
    return f"{response}\n\n{note}" if response else note


def sanitize_assistant_response(text: str) -> str:
    text = _URL.sub("", text)
    text = _APPROVAL_REFERENCE.sub(
        "Use the approval controls in this chat instead.",
        text,
    )
    return _OPAQUE_CREDENTIAL.sub("[redacted]", text)


def _money(value: Any) -> str:
    try:
        amount = Decimal(str(value)).quantize(Decimal("0.01"))
    except (InvalidOperation, TypeError, ValueError):
        return "₹0.00"
    return f"₹{amount:,.2f}"


def local_delivery_time(value: str | datetime | None, city: str | None) -> str | None:
    if not value or not city:
        return None
    supported_city = next(
        (name for name in CITY_CENTERS if name.casefold() == city.casefold()),
        None,
    )
    if supported_city is None:
        return None
    try:
        zone = ZoneInfo("Asia/Kolkata")
    except ZoneInfoNotFoundError:
        return None
    try:
        instant = (
            value
            if isinstance(value, datetime)
            else datetime.fromisoformat(value.replace("Z", "+00:00"))
        )
    except ValueError:
        return None
    if instant.tzinfo is None:
        return None
    return f"{instant.astimezone(zone).strftime('%I:%M %p').lstrip('0')} IST (Asia/Kolkata)"


def format_checkout_preview(
    preview: dict[str, Any],
    *,
    city: str | None,
    allergens: list[str] | tuple[str, ...],
) -> str:
    lines = ["Checkout preview:"]
    for item in preview.get("items", []):
        name = str(item.get("name") or item.get("dish_name") or "Dish")
        restaurant = item.get("restaurant_name")
        quantity = item.get("quantity", 0)
        unit_price = item.get("unit_price", item.get("price", "0"))
        line_total = item.get("line_total", Decimal(str(unit_price)) * int(quantity or 0))
        prefix = f"{restaurant} — " if restaurant else ""
        lines.append(
            f"- {prefix}{name} × {quantity} at {_money(unit_price)} each "
            f"= {_money(line_total)}"
        )
    lines.extend(
        [
            f"Subtotal: {_money(preview.get('subtotal', 0))}",
            f"Delivery fee: {_money(preview.get('delivery_fee', 0))}",
            f"Total: {_money(preview.get('total', 0))}",
            f"Delivery address: {preview.get('delivery_address', 'Not available')}",
            (
                "Estimated delivery duration: "
                f"{preview.get('estimated_delivery_minutes', 'unknown')} minutes"
            ),
        ]
    )
    delivery_time = local_delivery_time(
        preview.get("estimated_delivery_at"),
        city,
    )
    if delivery_time:
        lines.append(f"Estimated delivery time: {delivery_time}")
    note = allergen_safety_note(allergens)
    if note:
        lines.append(note)
    lines.append("Reply “confirm and place my order” to authorize this preview.")
    if Decimal(str(preview.get("total", 0))) > Decimal("2000"):
        lines.append(
            "Because this order exceeds ₹2,000, a second separate confirmation will "
            "be required before placement."
        )
    return "\n".join(lines)


def format_placed_order(order: dict[str, Any]) -> str:
    order_id = order.get("id")
    status = order.get("status", "PLACED")
    if order_id is None:
        return f"Your order was placed with status {status}."
    return f"Your order #{order_id} was placed successfully. Current status: {status}."

from __future__ import annotations

import re


_QUOTE_EDGES = "\"'`“”‘’"
_APPROVE_COMMANDS = {
    "yes confirm and place my order",
    "confirm and place my order",
    "confirm the order",
    "yes place it",
    "yes place my order",
    "place my order now",
    "yes place the order",
}
_REJECT_COMMANDS = {
    "no",
    "no thanks",
    "no thank you",
    "do not place it",
    "don't place it",
    "do not place my order",
    "don't place my order",
    "reject this order",
    "cancel this order",
}
_LATEST_ORDER_COMMANDS = {
    "track my latest order": "track",
    "track my most recent order": "track",
    "track the order i just placed": "track",
    "where is my order": "track",
    "where's my order": "track",
    "cancel my latest order": "cancel",
    "cancel my most recent order": "cancel",
    "cancel the order i just placed": "cancel",
}


def _command_text(text: str) -> str | None:
    value = text.strip()
    if not value or value[0] in _QUOTE_EDGES or value[-1] in _QUOTE_EDGES:
        return None
    if value.startswith(">"):
        return None
    value = re.sub(r"[.!?]+$", "", value.lower())
    value = re.sub(r"[,;:]+", " ", value)
    return " ".join(value.split())


def parse_approval_intent(
    text: str,
    *,
    has_pending_approval: bool,
    last_assistant_requested_approval: bool,
) -> str | None:
    command = _command_text(text)
    if command is None:
        return None
    if command in _APPROVE_COMMANDS:
        return "approve"
    if not has_pending_approval:
        return None
    if command in _REJECT_COMMANDS:
        return "reject"
    if command in {"yes", "yes please"} and last_assistant_requested_approval:
        return "approve"
    return None


def parse_latest_order_intent(text: str) -> str | None:
    command = _command_text(text)
    if command is None:
        return None
    return _LATEST_ORDER_COMMANDS.get(command)

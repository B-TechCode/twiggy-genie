from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from app.guardrails.safety import normalize_allergens


_DIET_ORDER = {"jain": 0, "veg": 1, "eggetarian": 2, "nonveg": 3}
_ALLERGEN_WORDS = {
    "peanut": r"peanuts?|groundnuts?",
    "tree_nut": r"tree[\s_-]*nuts?|(?<![a-z])nuts?\b",
    "dairy": r"dairy|milk",
    "shellfish": r"shell[\s_-]*fish|crustaceans?|prawns?|shrimps?|crabs?|lobsters?",
    "gluten": r"gluten|wheat",
    "soy": r"soy(?:a|beans?)?",
    "egg": r"eggs?",
}
_NEGATION = re.compile(
    r"\b(?:no|without|avoid|allergic|allergy|free(?:\s+(?:from|of))?|exclude|"
    r"don['’]?t\s+include)\b",
    re.IGNORECASE,
)
_QUANTITY_CHANGE = re.compile(
    r"\b(?:make\s+(?:it|that)\s+(?=\d|one\b|two\b|three\b|four\b|five\b|six\b|seven\b|eight\b|nine\b|ten\b)|change\s+the\s+quantity|set\s+the\s+quantity|"
    r"update\s+the\s+quantity|quantity\s+to)\b",
    re.IGNORECASE,
)
_VAGUE_FOOD_REQUEST = re.compile(
    r"\b(?:something|anything)\s+(?:nice|good|tasty|delicious|light)\b|"
    r"\bsurprise\s+me\b",
    re.IGNORECASE,
)


def extract_session_restrictions(text: str, previous: dict[str, Any]) -> dict[str, Any]:
    restrictions = {
        "allergens": normalize_allergens(previous.get("allergens", [])),
        "diet": previous.get("diet"),
        "budget": previous.get("budget"),
        "spice_level": previous.get("spice_level"),
    }
    lowered = text.lower()

    for allergen, pattern in _ALLERGEN_WORDS.items():
        if allergen in restrictions["allergens"]:
            continue
        matches = re.finditer(rf"\b(?:{pattern})\b", text, re.IGNORECASE)
        if any(
            _NEGATION.search(text[max(0, match.start() - 32):match.start()])
            or re.match(
                r"\s*(?:[- ]\s*)?(?:free\b|allergic\b|allergy\b)",
                text[match.end():match.end() + 24],
                re.IGNORECASE,
            )
            for match in matches
        ):
            restrictions["allergens"].append(allergen)
    restrictions["allergens"] = normalize_allergens(restrictions["allergens"])

    requested_diet = None
    if re.search(r"\bjain(?:[-\s]+friendly)?\b", lowered):
        requested_diet = "jain"
    elif re.search(r"\beggetarian\b", lowered):
        requested_diet = "eggetarian"
    elif re.search(r"\bnon[\s-]?veg(?:etarian)?\b", lowered):
        requested_diet = "nonveg"
    elif re.search(r"\bvegetarian\b|\bveg(?:etarian)?\b", lowered):
        requested_diet = "veg"
    if requested_diet is not None:
        old_diet = restrictions["diet"]
        if old_diet is None or _DIET_ORDER[requested_diet] < _DIET_ORDER[old_diet]:
            restrictions["diet"] = requested_diet

    budget_match = re.search(
        r"\b(?:under|below|within|up\s+to|less\s+than|budget(?:\s+of)?)"
        r"\s*(?:₹|rs\.?\s*)?([\d,]+)",
        text,
        re.IGNORECASE,
    )
    if budget_match:
        requested_budget = Decimal(budget_match.group(1).replace(",", ""))
        prior_budget = (
            Decimal(str(restrictions["budget"]))
            if restrictions["budget"] is not None
            else None
        )
        restrictions["budget"] = str(
            min(prior_budget, requested_budget)
            if prior_budget is not None
            else requested_budget
        )

    if "very spicy" in lowered or "extra spicy" in lowered:
        restrictions["spice_level"] = max(int(restrictions["spice_level"] or 0), 5)
    elif "spicy" in lowered:
        restrictions["spice_level"] = max(int(restrictions["spice_level"] or 0), 4)
    return restrictions


def apply_session_restrictions(
    tool_name: str,
    arguments: dict[str, Any],
    *,
    profile: dict[str, Any],
    session: dict[str, Any],
) -> dict[str, Any]:
    prepared = dict(arguments)
    if tool_name not in {
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "update_cart_item",
    }:
        return prepared

    diets = [
        diet for diet in (
            profile.get("diet"),
            session.get("diet"),
            prepared.get("diet"),
        ) if diet in _DIET_ORDER
    ]
    if diets:
        prepared["diet"] = min(diets, key=_DIET_ORDER.__getitem__)

    allergens = normalize_allergens(
        list(profile.get("allergens") or [])
        + list(session.get("allergens") or [])
        + list(prepared.get("allergens") or [])
        + list(prepared.get("additional_allergens") or [])
    )
    if tool_name in {"search_restaurants", "get_menu"}:
        prepared["allergens"] = allergens
    else:
        prepared["additional_allergens"] = allergens

    budgets = [
        Decimal(str(value))
        for value in (
            profile.get("default_budget"),
            session.get("budget"),
            prepared.get("budget"),
        )
        if value is not None
    ]
    if budgets:
        prepared["budget"] = min(budgets)

    if session.get("spice_level") and tool_name in {"search_restaurants", "get_menu"}:
        prepared["spice_level"] = max(
            int(prepared.get("spice_level") or 0),
            int(session["spice_level"]),
        )
    return prepared


def is_quantity_change_request(text: str) -> bool:
    return bool(_QUANTITY_CHANGE.search(text))


def quantity_target(
    text: str, history: list[Any] | None, cart: dict[str, Any] | None,
) -> str | None:
    items = [
        item for item in (cart or {}).get("items", [])
        if isinstance(item, dict) and item.get("dish_id")
    ]
    if len(items) == 1:
        return str(items[0]["dish_id"])
    prior_messages = [
        str(getattr(message, "content", message))
        for message in reversed(history or [])
    ]
    for context in [text, *prior_messages]:
        lowered = context.lower()
        matches = [
            item
            for item in items
            if re.search(rf"\b{re.escape(str(item['dish_id']))}\b", lowered, re.I)
            or (
                item.get("name")
                and str(item["name"]).lower() in lowered
            )
        ]
        matched_ids = {str(item["dish_id"]) for item in matches}
        if matched_ids:
            if len(matched_ids) == 1:
                return next(iter(matched_ids))
            break
    return None


def clarification_for(
    text: str,
    profile: dict[str, Any],
    *,
    history: list[Any] | None = None,
    cart: dict[str, Any] | None = None,
) -> str | None:
    if (
        re.search(r"\b(?:affordable|cheap|inexpensive)\b", text, re.IGNORECASE)
        and profile.get("default_budget") is None
        and not re.search(r"\d", text)
    ):
        return "What maximum budget should I use?"
    if _VAGUE_FOOD_REQUEST.search(text):
        return "What kind of food would you like, such as a cuisine or dish?"
    if is_quantity_change_request(text):
        if quantity_target(text, history, cart):
            return None
        return "Which item in your cart should I set to that quantity?"
    return None


def mutation_is_explicit(tool_name: str, user_text: str) -> bool:
    text = user_text.lower()
    order_request = re.search(
        r"^(?:please\s+)?(?:order\s+|place\s+(?:my|the|an)\s+order\b)",
        text.strip(),
    ) and not re.search(r"\b(?:status|history|tracking|details|cancel)\b", text)
    if tool_name == "add_to_cart":
        return bool(
            order_request or re.search(r"\b(add|put|include|swap|replace)\b", text)
        )
    if tool_name == "update_cart_item":
        return is_quantity_change_request(text)
    if tool_name == "remove_cart_item":
        return bool(re.search(r"\b(remove|delete|swap|replace|take\s+out)\b", text))
    if tool_name == "preview_order":
        return bool(
            order_request or re.search(
                r"\b(preview|checkout)\b",
                text,
            )
        )
    if tool_name == "cancel_order":
        return bool(re.search(r"\bcancel\b", text))
    if tool_name == "track_order":
        return bool(re.search(r"\b(track|tracking|delivery\s+status)\b", text))
    return True

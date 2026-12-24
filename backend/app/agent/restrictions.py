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
    "shellfish": r"shell[\s_-]*fish|crustaceans?",
    "gluten": r"gluten|wheat",
}
_NEGATION = re.compile(
    r"\b(?:no|without|avoid|allergic|allergy|free\s+from|exclude|"
    r"don['’]?t\s+include)\b",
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
        match = re.search(pattern, text, re.IGNORECASE)
        if match and _NEGATION.search(text[max(0, match.start() - 28):match.start()]):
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


def clarification_for(text: str, profile: dict[str, Any]) -> str | None:
    if (
        re.search(r"\b(?:affordable|cheap|inexpensive)\b", text, re.IGNORECASE)
        and profile.get("default_budget") is None
        and not re.search(r"\d", text)
    ):
        return "What maximum budget should I use?"
    return None


def mutation_is_explicit(tool_name: str, user_text: str) -> bool:
    text = user_text.lower()
    if tool_name == "add_to_cart":
        return bool(
            re.search(r"\b(add|put|include|swap|replace)\b", text)
        )
    if tool_name == "update_cart_item":
        return bool(
            re.search(
                r"\b(?:make\s+it|make\s+that|change\s+the\s+quantity|"
                r"set\s+the\s+quantity|update\s+the\s+quantity|quantity\s+to)\b",
                text,
            )
        )
    if tool_name == "remove_cart_item":
        return bool(re.search(r"\b(remove|delete|swap|replace|take\s+out)\b", text))
    if tool_name == "preview_order":
        return bool(
            re.search(
                r"\b(preview|checkout|place\s+(?:my|the)\s+order|order\s+now)\b",
                text,
            )
        )
    if tool_name == "cancel_order":
        return bool(re.search(r"\bcancel\b", text))
    if tool_name == "track_order":
        return bool(re.search(r"\b(track|tracking|delivery\s+status)\b", text))
    return True

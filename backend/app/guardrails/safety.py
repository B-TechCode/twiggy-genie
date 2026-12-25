from decimal import Decimal

from app.models import Dish, Restaurant, UserProfile
from app.services.errors import CommerceError


UNPROCESSABLE_ENTITY = 422
CONFLICT = 409


ALLERGEN_ALIASES = {
    "eggs": "egg",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
    "groundnuts": "peanut",
    **dict.fromkeys(("prawn", "prawns", "shrimp", "shrimps", "crab", "crabs", "lobster", "lobsters"), "shellfish"),
    "peanuts": "peanut",
    "groundnut": "peanut",
    "nut": "tree_nut",
    "nuts": "tree_nut",
    "tree nuts": "tree_nut",
    "tree_nuts": "tree_nut",
    "treenut": "tree_nut",
    "milk": "dairy",
    "dairy": "dairy",
    "shell_fish": "shellfish",
    "shell fish": "shellfish",
    "crustacean": "shellfish",
    "crustaceans": "shellfish",
    "gluten": "gluten",
    "wheat": "gluten",
}


def normalize_allergen(value: str) -> str:
    token = value.strip().lower().replace("-", "_").replace(" ", "_")
    token = ALLERGEN_ALIASES.get(token, token)
    token = ALLERGEN_ALIASES.get(token.replace("_", " "), token)
    return token


def normalize_allergens(values: list[str] | None) -> list[str]:
    return sorted({normalize_allergen(value) for value in (values or []) if value.strip()})


def validate_diet(dish: Dish, profile: UserProfile) -> None:
    validate_diet_value(dish, profile.diet)


def validate_diet_value(dish: Dish, diet: str) -> None:
    dietary_category = (dish.dietary_category or "").strip().lower()
    diet = diet.strip().lower()
    if diet not in {"veg", "jain", "eggetarian", "nonveg"}:
        raise CommerceError(
            status_code=UNPROCESSABLE_ENTITY,
            detail="Unsupported diet value.",
        )
    if diet == "veg":
        allowed = dietary_category == "veg"
    elif diet == "jain":
        allowed = dietary_category == "veg" and dish.jain_friendly
    elif diet == "eggetarian":
        allowed = dietary_category in {"veg", "egg", "eggetarian"}
    else:
        allowed = dietary_category in {"veg", "egg", "eggetarian", "nonveg"}
    if not allowed:
        raise CommerceError(
            status_code=UNPROCESSABLE_ENTITY,
            detail={
                "code": "DIET_RESTRICTION",
                "message": "This dish conflicts with the user's dietary preference.",
            },
        )


def validate_allergens(dish: Dish, profile: UserProfile, additional: list[str] | None = None) -> None:
    restricted = set(normalize_allergens(profile.allergens))
    restricted.update(normalize_allergens(additional))
    dish_allergens = set(normalize_allergens(dish.allergens))
    conflicts = sorted(restricted.intersection(dish_allergens))
    if conflicts:
        raise CommerceError(
            status_code=UNPROCESSABLE_ENTITY,
            detail={
                "code": "ALLERGEN_RESTRICTION",
                "allergens": conflicts,
                "message": "This dish conflicts with the user's allergen restrictions.",
            },
        )


def validate_restaurant_open(dish: Dish) -> None:
    if not dish.is_available:
        raise CommerceError(
            status_code=CONFLICT,
            detail={
                "code": "DISH_UNAVAILABLE",
                "message": "This dish is currently unavailable.",
            },
        )
    restaurant: Restaurant = dish.restaurant
    if restaurant is None or not restaurant.is_available:
        raise CommerceError(
            status_code=CONFLICT,
            detail={
                "code": "RESTAURANT_CLOSED",
                "message": "This restaurant is currently closed.",
            },
        )


def validate_quantity(quantity: int) -> None:
    if quantity < 1 or quantity > 100:
        raise CommerceError(
            status_code=UNPROCESSABLE_ENTITY,
            detail="Quantity must be between 1 and 100.",
        )


def validate_budget(total: Decimal, profile: UserProfile, explicit_budget: Decimal | None = None) -> None:
    budgets = [
        budget
        for budget in (profile.default_budget, explicit_budget)
        if budget is not None
    ]
    budget = min(budgets) if budgets else None
    if budget is not None and total > budget:
        raise CommerceError(
            status_code=UNPROCESSABLE_ENTITY,
            detail={
                "code": "BUDGET_EXCEEDED",
                "budget": str(budget),
                "total": str(total),
                "message": "The cart total exceeds the allowed budget.",
            },
        )

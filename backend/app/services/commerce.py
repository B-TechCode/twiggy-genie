from __future__ import annotations

import hashlib
import json
import secrets
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from functools import wraps
from typing import Callable, Concatenate, ParamSpec, Protocol, TypeVar

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.guardrails.safety import (
    normalize_allergens,
    validate_allergens,
    validate_budget,
    validate_diet,
    validate_diet_value,
    validate_quantity,
    validate_restaurant_open,
)
from app.models import (
    Cart,
    CartItem,
    Confirmation,
    Dish,
    Order,
    OrderItem,
    Restaurant,
    User,
    UserProfile,
)
from app.services.errors import CommerceError
from app.utils.datetime import serialize_utc_datetime, utcnow
from app.utils.delivery import CITY_CENTERS, calculate_eta_minutes

P = ParamSpec("P")
R = TypeVar("R")


def _rollback_on_commerce_error(
    function: Callable[Concatenate[Session, P], R],
) -> Callable[Concatenate[Session, P], R]:
    @wraps(function)
    def wrapped(db: Session, *args: P.args, **kwargs: P.kwargs) -> R:
        try:
            return function(db, *args, **kwargs)
        except CommerceError:
            db.rollback()
            raise

    return wrapped


@dataclass(frozen=True)
class RestaurantSearchFilters:
    city: str | None = None
    cuisine: str | None = None
    rating: Decimal | None = None
    diet: str | None = None
    jain_friendly: bool | None = None
    allergens: tuple[str, ...] = ()
    min_price: Decimal | None = None
    max_price: Decimal | None = None
    spice_level: int | None = None
    max_prep_minutes: int | None = None
    max_eta: int | None = None
    budget: Decimal | None = None
    available: bool | None = None
    latitude: float | None = None
    longitude: float | None = None
    page: int = 1
    page_size: int = 20


@dataclass(frozen=True)
class MenuFilters:
    diet: str | None = None
    jain_friendly: bool | None = None
    allergens: tuple[str, ...] = ()
    max_price: Decimal | None = None
    budget: Decimal | None = None
    spice_level: int | None = None
    page: int = 1
    page_size: int = 20


@dataclass(frozen=True)
class CartItemInput:
    dish_id: str
    quantity: int = 1
    additional_allergens: tuple[str, ...] = ()
    budget: Decimal | None = None


class HighValueApprovalPolicy(Protocol):
    def require_explicit_user_approval(
        self,
        user: User,
        confirmation: Confirmation,
    ) -> None: ...


@dataclass
class _AllergenPolicy:
    allergens: list[str]


def _error(status_code: int, code: str, message: str) -> CommerceError:
    return CommerceError(status_code, {"code": code, "message": message})


def _profile(user: User) -> UserProfile:
    if user.profile is None:
        raise CommerceError(422, "A user profile is required.")
    return user.profile


def _coordinates(
    profile: UserProfile | None,
    latitude: float | None,
    longitude: float | None,
) -> tuple[Decimal | None, Decimal | None]:
    if latitude is not None and longitude is not None:
        return Decimal(str(latitude)), Decimal(str(longitude))
    if profile is not None and profile.latitude is not None and profile.longitude is not None:
        return profile.latitude, profile.longitude
    if profile is not None and profile.city in CITY_CENTERS:
        return CITY_CENTERS[profile.city]
    return None, None


def _matches_dish(
    dish: Dish,
    profile: UserProfile | None,
    requested_diet: str | None,
    allergens: list[str],
) -> bool:
    try:
        if profile is not None:
            validate_diet(dish, profile)
        if requested_diet:
            validate_diet_value(dish, requested_diet)
        if allergens:
            validate_allergens(dish, _AllergenPolicy(allergens))
    except CommerceError:
        return False
    return True


def _serialize_restaurant(restaurant: Restaurant) -> dict:
    return {
        "id": restaurant.id,
        "name": restaurant.name,
        "city": restaurant.city,
        "cuisine": restaurant.cuisines,
        "rating": float(restaurant.rating) if restaurant.rating is not None else None,
        "is_available": restaurant.is_available,
        "latitude": float(restaurant.latitude) if restaurant.latitude is not None else None,
        "longitude": float(restaurant.longitude) if restaurant.longitude is not None else None,
    }


@_rollback_on_commerce_error
def search_restaurants(
    db: Session,
    user: User | None,
    filters: RestaurantSearchFilters,
) -> dict:
    profile = user.profile if user is not None else None
    requested_diet = filters.diet.strip().lower() if filters.diet else None
    effective_diet = requested_diet or (profile.diet if profile else None)
    if effective_diet not in {None, "veg", "jain", "eggetarian", "nonveg"}:
        raise CommerceError(422, "Unsupported diet value.")
    allergens = normalize_allergens(list(filters.allergens))
    if profile:
        allergens = sorted(set(allergens).union(normalize_allergens(profile.allergens)))

    if (filters.latitude is None) != (filters.longitude is None):
        raise CommerceError(422, "Latitude and longitude must be supplied together.")
    user_lat, user_lng = _coordinates(profile, filters.latitude, filters.longitude)
    if user_lat is None and filters.city in CITY_CENTERS:
        user_lat, user_lng = CITY_CENTERS[filters.city]

    statement = select(Restaurant)
    if filters.city:
        statement = statement.where(Restaurant.city == filters.city)
    if filters.rating is not None:
        statement = statement.where(Restaurant.rating >= filters.rating)
    statement = statement.where(
        Restaurant.is_available
        == (filters.available if filters.available is not None else True)
    )
    restaurants = list(db.scalars(statement))
    if filters.cuisine:
        restaurants = [
            restaurant
            for restaurant in restaurants
            if filters.cuisine.lower()
            in {value.lower() for value in (restaurant.cuisines or [])}
        ]

    eligible = []
    for restaurant in restaurants:
        dish_statement = select(Dish).where(
            Dish.restaurant_id == restaurant.id,
            Dish.is_available.is_(True),
        )
        if filters.min_price is not None:
            dish_statement = dish_statement.where(Dish.price >= filters.min_price)
        if filters.max_price is not None:
            dish_statement = dish_statement.where(Dish.price <= filters.max_price)
        if filters.budget is not None:
            dish_statement = dish_statement.where(Dish.price <= filters.budget)
        if filters.spice_level is not None:
            dish_statement = dish_statement.where(
                Dish.spice_level == str(filters.spice_level)
            )
        if filters.max_prep_minutes is not None:
            dish_statement = dish_statement.where(
                Dish.prep_minutes <= filters.max_prep_minutes
            )
        if filters.jain_friendly is not None:
            dish_statement = dish_statement.where(
                Dish.jain_friendly == filters.jain_friendly
            )
        for dish in db.scalars(dish_statement):
            if not _matches_dish(dish, profile, requested_diet, allergens):
                continue
            eta = calculate_eta_minutes(
                dish.prep_minutes,
                restaurant.latitude
                if restaurant.latitude is not None
                else CITY_CENTERS.get(restaurant.city, (None, None))[0],
                restaurant.longitude
                if restaurant.longitude is not None
                else CITY_CENTERS.get(restaurant.city, (None, None))[1],
                user_lat,
                user_lng,
                get_settings().delivery_speed_kmh,
            )
            if filters.max_eta is not None and eta["eta_minutes"] > filters.max_eta:
                continue
            eligible.append(restaurant)
            break
    total = len(eligible)
    start = (filters.page - 1) * filters.page_size
    return {
        "total": total,
        "page": filters.page,
        "page_size": filters.page_size,
        "items": [
            _serialize_restaurant(row)
            for row in eligible[start : start + filters.page_size]
        ],
    }


@_rollback_on_commerce_error
def get_restaurant(db: Session, restaurant_id: str) -> dict:
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise CommerceError(404, "Restaurant not found")
    return _serialize_restaurant(restaurant)


@_rollback_on_commerce_error
def get_menu(
    db: Session,
    user: User | None,
    restaurant_id: str,
    filters: MenuFilters,
) -> dict:
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise CommerceError(404, "Restaurant not found")
    profile = user.profile if user is not None else None
    requested_diet = filters.diet.strip().lower() if filters.diet else None
    effective_diet = requested_diet or (profile.diet if profile else None)
    if effective_diet and effective_diet not in {"veg", "jain", "eggetarian", "nonveg"}:
        raise CommerceError(422, "Unsupported diet value.")
    allergens = normalize_allergens(list(filters.allergens))
    if profile:
        allergens = sorted(set(allergens).union(normalize_allergens(profile.allergens)))
    statement = select(Dish).where(
        Dish.restaurant_id == restaurant_id,
        Dish.is_available.is_(True),
    )
    if filters.jain_friendly is not None:
        statement = statement.where(Dish.jain_friendly == filters.jain_friendly)
    if filters.max_price is not None:
        statement = statement.where(Dish.price <= filters.max_price)
    if filters.budget is not None:
        statement = statement.where(Dish.price <= filters.budget)
    if filters.spice_level is not None:
        statement = statement.where(Dish.spice_level == str(filters.spice_level))
    eligible = [
        dish
        for dish in db.scalars(statement)
        if _matches_dish(dish, profile, requested_diet, allergens)
    ]
    user_lat, user_lng = _coordinates(profile, None, None)
    center = CITY_CENTERS.get(restaurant.city, (None, None))
    lat = restaurant.latitude if restaurant.latitude is not None else center[0]
    lng = restaurant.longitude if restaurant.longitude is not None else center[1]

    def delivery_minutes(dish: Dish) -> int | None:
        if None in (user_lat, user_lng, lat, lng, dish.prep_minutes):
            return None
        return calculate_eta_minutes(
            dish.prep_minutes, lat, lng, user_lat, user_lng, get_settings().delivery_speed_kmh,
        )["eta_minutes"]

    start = (filters.page - 1) * filters.page_size
    return {
        "restaurant_id": restaurant_id,
        "total": len(eligible),
        "page": filters.page,
        "page_size": filters.page_size,
        "items": [
            {
                "id": dish.id,
                "restaurant_id": dish.restaurant_id,
                "name": dish.name,
                "price": dish.price,
                "dietary_category": dish.dietary_category,
                "jain_friendly": dish.jain_friendly,
                "allergens": dish.allergens,
                "spice_level": int(dish.spice_level) if dish.spice_level else 0,
                "prep_minutes": dish.prep_minutes,
                "estimated_delivery_minutes": delivery_minutes(dish),
                "rating": float(dish.rating) if dish.rating is not None else None,
                "is_available": dish.is_available,
            }
            for dish in eligible[start : start + filters.page_size]
        ],
    }


def get_or_create_cart(db: Session, user: User, *, lock: bool = False) -> Cart:
    statement = select(Cart).where(Cart.user_id == user.id)
    if lock:
        statement = statement.with_for_update()
    cart = db.scalar(statement)
    if cart is None:
        cart = Cart(user_id=user.id, version=1, restrictions={})
        db.add(cart)
        db.flush()
    user.cart = cart
    return cart


def invalidate_confirmations(db: Session, user_id: int) -> None:
    now = utcnow()
    db.query(Confirmation).filter(
        Confirmation.user_id == user_id,
        Confirmation.consumed_at.is_(None),
    ).update({"expires_at": now, "consumed_at": now})


def get_cart_items(
    db: Session,
    cart: Cart,
    *,
    lock: bool = False,
) -> list[tuple[CartItem, Dish]]:
    items = list(db.scalars(select(CartItem).where(CartItem.cart_id == cart.id)))
    rows = []
    for item in items:
        statement = select(Dish).where(Dish.id == item.dish_id)
        if lock:
            statement = statement.with_for_update()
        dish = db.scalar(statement)
        if dish is None:
            continue
        if lock:
            dish.restaurant = db.scalar(
                select(Restaurant)
                .where(Restaurant.id == dish.restaurant_id)
                .with_for_update()
            )
        rows.append((item, dish))
    return rows


def calculate_cart_subtotal(db: Session, cart: Cart) -> Decimal:
    return sum(
        (dish.price * item.quantity for item, dish in get_cart_items(db, cart)),
        start=Decimal("0"),
    )


def cart_fingerprint(cart: Cart, profile: UserProfile) -> str:
    items = []
    for item in sorted(cart.items, key=lambda value: value.dish_id):
        dish = item.dish
        restaurant = dish.restaurant if dish is not None else None
        items.append({
            "dish_id": item.dish_id,
            "quantity": item.quantity,
            "price": str(dish.price) if dish is not None else None,
            "diet": dish.dietary_category if dish is not None else None,
            "jain_friendly": dish.jain_friendly if dish is not None else None,
            "allergens": normalize_allergens(dish.allergens) if dish is not None else [],
            "dish_available": dish.is_available if dish is not None else False,
            "restaurant_open": restaurant.is_available if restaurant is not None else False,
            "prep_minutes": dish.prep_minutes if dish is not None else None,
            "restaurant_latitude": (
                str(restaurant.latitude)
                if restaurant is not None and restaurant.latitude is not None
                else None
            ),
            "restaurant_longitude": (
                str(restaurant.longitude)
                if restaurant is not None and restaurant.longitude is not None
                else None
            ),
        })
    payload = {
        "items": items,
        "diet": profile.diet,
        "allergens": normalize_allergens(profile.allergens),
        "session_allergens": normalize_allergens(
            (cart.restrictions or {}).get("allergens", [])
        ),
        "session_budget": (cart.restrictions or {}).get("budget"),
        "address": profile.delivery_address,
        "city": profile.city,
        "latitude": str(profile.latitude) if profile.latitude is not None else None,
        "longitude": str(profile.longitude) if profile.longitude is not None else None,
        "profile_budget": (
            str(profile.default_budget) if profile.default_budget is not None else None
        ),
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def cart_response(db: Session, cart: Cart) -> dict:
    items = []
    for item, dish in get_cart_items(db, cart):
        items.append({
            "dish_id": dish.id,
            "restaurant_id": dish.restaurant_id,
            "name": dish.name,
            "quantity": item.quantity,
            "unit_price": dish.price,
            "line_total": dish.price * item.quantity,
            "dietary_category": dish.dietary_category,
            "jain_friendly": dish.jain_friendly,
            "allergens": dish.allergens,
            "spice_level": int(dish.spice_level) if dish.spice_level else 0,
        })
    subtotal = sum((row["line_total"] for row in items), start=Decimal("0"))
    return {
        "cart_id": cart.id,
        "version": cart.version,
        "items": items,
        "subtotal": subtotal,
        "delivery_fee": Decimal("0"),
        "total": subtotal,
    }


@_rollback_on_commerce_error
def view_cart(db: Session, user: User) -> dict:
    cart = get_or_create_cart(db, user, lock=True)
    db.commit()
    return cart_response(db, cart)


def _cart_budget(cart: Cart) -> Decimal | None:
    budget = (cart.restrictions or {}).get("budget")
    return Decimal(str(budget)) if budget is not None else None


def _effective_budget(cart: Cart, requested: Decimal | None) -> Decimal | None:
    existing = _cart_budget(cart)
    if requested is None:
        return existing
    return min(existing, requested) if existing is not None else requested


def _effective_allergens(cart: Cart, requested: tuple[str, ...]) -> list[str]:
    current = normalize_allergens((cart.restrictions or {}).get("allergens", []))
    return sorted(set(current).union(normalize_allergens(list(requested))))


@_rollback_on_commerce_error
def add_to_cart(db: Session, user: User, item_input: CartItemInput) -> dict:
    validate_quantity(item_input.quantity)
    dish = db.get(Dish, item_input.dish_id)
    if dish is None:
        raise CommerceError(404, "Dish not found")
    validate_restaurant_open(dish)
    validate_diet(dish, _profile(user))
    cart = get_or_create_cart(db, user, lock=True)
    allergens = _effective_allergens(cart, item_input.additional_allergens)
    validate_allergens(dish, user.profile, allergens)
    existing = next((item for item in cart.items if item.dish_id == dish.id), None)
    quantity = item_input.quantity + (existing.quantity if existing else 0)
    validate_quantity(quantity)
    budget = _effective_budget(cart, item_input.budget)
    subtotal = calculate_cart_subtotal(db, cart) + dish.price * item_input.quantity
    validate_budget(subtotal, user.profile, budget)
    if existing is None:
        db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=item_input.quantity))
    else:
        existing.quantity = quantity
    cart.restrictions = dict(cart.restrictions or {})
    if allergens:
        cart.restrictions["allergens"] = allergens
    if budget is not None:
        cart.restrictions["budget"] = str(budget)
    db.flush()
    cart.version += 1
    invalidate_confirmations(db, user.id)
    db.commit()
    db.refresh(cart)
    return cart_response(db, cart)


@_rollback_on_commerce_error
def update_cart_item(
    db: Session,
    user: User,
    dish_id: str,
    item_input: CartItemInput,
) -> dict:
    validate_quantity(item_input.quantity)
    cart = get_or_create_cart(db, user, lock=True)
    item = next((value for value in cart.items if value.dish_id == dish_id), None)
    if item is None:
        raise CommerceError(404, "Cart item not found")
    dish = db.get(Dish, dish_id)
    if dish is None:
        raise CommerceError(404, "Dish not found")
    validate_restaurant_open(dish)
    validate_diet(dish, _profile(user))
    allergens = _effective_allergens(cart, item_input.additional_allergens)
    validate_allergens(dish, user.profile, allergens)
    budget = _effective_budget(cart, item_input.budget)
    subtotal = calculate_cart_subtotal(db, cart) - dish.price * item.quantity
    subtotal += dish.price * item_input.quantity
    validate_budget(subtotal, user.profile, budget)
    item.quantity = item_input.quantity
    cart.restrictions = dict(cart.restrictions or {})
    if allergens:
        cart.restrictions["allergens"] = allergens
    if budget is not None:
        cart.restrictions["budget"] = str(budget)
    db.flush()
    cart.version += 1
    invalidate_confirmations(db, user.id)
    db.commit()
    db.refresh(cart)
    return cart_response(db, cart)


@_rollback_on_commerce_error
def remove_cart_item(db: Session, user: User, dish_id: str) -> dict:
    cart = get_or_create_cart(db, user, lock=True)
    item = next((value for value in cart.items if value.dish_id == dish_id), None)
    if item is None:
        raise CommerceError(404, "Cart item not found")
    db.delete(item)
    db.flush()
    cart.version += 1
    invalidate_confirmations(db, user.id)
    db.commit()
    db.refresh(cart)
    return cart_response(db, cart)


@_rollback_on_commerce_error
def clear_cart(db: Session, user: User) -> dict:
    cart = get_or_create_cart(db, user, lock=True)
    for item in list(cart.items):
        db.delete(item)
    cart.restrictions = {}
    db.flush()
    cart.version += 1
    invalidate_confirmations(db, user.id)
    db.commit()
    db.refresh(cart)
    return cart_response(db, cart)


def validate_checkout_cart(
    db: Session,
    user: User,
    cart: Cart,
    *,
    lock: bool = True,
) -> list[tuple[CartItem, Dish]]:
    if not cart.items:
        raise _error(409, "CART_EMPTY", "The cart is empty.")
    profile = _profile(user)
    rows = get_cart_items(db, cart, lock=lock)
    for _, dish in rows:
        validate_restaurant_open(dish)
        validate_diet(dish, profile)
        validate_allergens(
            dish,
            profile,
            (cart.restrictions or {}).get("allergens", []),
        )
    subtotal = sum(
        (dish.price * item.quantity for item, dish in rows),
        start=Decimal("0"),
    )
    validate_budget(subtotal, profile, _cart_budget(cart))
    return rows


def cart_delivery_estimates(
    db: Session,
    cart: Cart,
    profile: UserProfile,
) -> tuple[list[dict], dict]:
    user_lat, user_lng = _coordinates(profile, None, None)
    estimates = []
    overall = {
        "distance_km": 0.0,
        "travel_minutes": 0,
        "preparation_minutes": 0,
        "eta_minutes": 0,
    }
    for item, dish in get_cart_items(db, cart):
        restaurant = dish.restaurant
        center = CITY_CENTERS.get(restaurant.city if restaurant else "", (None, None))
        eta = calculate_eta_minutes(
            dish.prep_minutes,
            restaurant.latitude if restaurant and restaurant.latitude is not None else center[0],
            restaurant.longitude if restaurant and restaurant.longitude is not None else center[1],
            user_lat,
            user_lng,
            get_settings().delivery_speed_kmh,
        )
        estimates.append({"dish_id": dish.id, "quantity": item.quantity, **eta})
        if eta["eta_minutes"] > overall["eta_minutes"]:
            overall = eta
    return estimates, overall


def _delivery_address(profile: UserProfile | None) -> str:
    if profile is None or not profile.delivery_address:
        raise CommerceError(
            422,
            "A delivery address is required before previewing or placing an order.",
        )
    return profile.delivery_address


@_rollback_on_commerce_error
def preview_order(db: Session, user: User) -> dict:
    cart = get_or_create_cart(db, user, lock=True)
    profile = db.scalar(
        select(UserProfile).where(UserProfile.user_id == user.id).with_for_update()
    )
    address = _delivery_address(profile)
    rows = validate_checkout_cart(db, user, cart, lock=True)
    subtotal = sum((dish.price * item.quantity for item, dish in rows), Decimal("0"))
    item_etas, overall_eta = cart_delivery_estimates(db, cart, profile)
    now = utcnow()
    confirmation_id = secrets.token_urlsafe(32)
    requires_additional = subtotal > Decimal("2000")
    approval_id = secrets.token_urlsafe(32) if requires_additional else None
    confirmation = Confirmation(
        confirmation_id=confirmation_id,
        user_id=user.id,
        cart_version=cart.version,
        cart_fingerprint=cart_fingerprint(cart, profile),
        total=subtotal,
        delivery_address=address,
        expires_at=now + timedelta(seconds=get_settings().confirmation_ttl_seconds),
        requires_additional_confirmation=requires_additional,
        additional_approval_id=approval_id,
    )
    db.add(confirmation)
    db.commit()
    return {
        "items": cart_response(db, cart)["items"],
        "subtotal": subtotal,
        "delivery_fee": Decimal("0"),
        "total": subtotal,
        "delivery_address": address,
        "estimated_delivery_minutes": overall_eta["eta_minutes"],
        "estimated_delivery_at": serialize_utc_datetime(
            now + timedelta(minutes=overall_eta["eta_minutes"])
        ),
        "item_delivery_estimates": item_etas,
        "confirmation_id": confirmation_id,
        "confirmation_expires_at": serialize_utc_datetime(
            confirmation.expires_at
        ),
        "requires_additional_confirmation": requires_additional,
        "additional_approval_id": approval_id,
    }


def _derive_status(order: Order) -> str:
    settings = get_settings()
    if order.status == "CANCELLED":
        return "CANCELLED"
    created = order.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=utcnow().tzinfo)
    elapsed = (utcnow() - created).total_seconds() / 60
    if elapsed >= settings.order_delivered_minutes:
        return "DELIVERED"
    if elapsed >= settings.order_out_for_delivery_minutes:
        return "OUT_FOR_DELIVERY"
    if elapsed >= settings.order_preparing_minutes:
        return "PREPARING"
    if elapsed >= settings.order_accepted_minutes:
        return "ACCEPTED"
    return "PLACED"


def _refresh_order_status(db: Session, order: Order) -> None:
    status_value = _derive_status(order)
    if status_value != order.status:
        order.status = status_value
        order.status_updated_at = utcnow()
        db.commit()


def _order_response(db: Session, order: Order) -> dict:
    _refresh_order_status(db, order)
    return {
        "id": order.id,
        "status": order.status,
        "subtotal": order.subtotal,
        "delivery_fee": order.delivery_fee,
        "total": order.total,
        "delivery_address": order.delivery_address,
        "expected_delivery_at": serialize_utc_datetime(order.expected_delivery_at),
        "status_updated_at": serialize_utc_datetime(order.status_updated_at),
        "items": [
            {
                "dish_id": item.dish_id,
                "dish_name": item.dish_name,
                "restaurant_id": item.restaurant_id_snapshot,
                "restaurant_name": item.restaurant_name,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "line_total": item.unit_price * item.quantity,
            }
            for item in order.items
        ],
    }


def _owned_confirmation(
    db: Session,
    user: User,
    confirmation_id: str,
) -> Confirmation:
    confirmation = db.scalar(
        select(Confirmation)
        .where(Confirmation.confirmation_id == confirmation_id)
        .with_for_update()
    )
    if confirmation is None:
        raise CommerceError(
            404,
            {"code": "CONFIRMATION_INVALID", "message": "Confirmation ID is invalid."},
        )
    if confirmation.user_id != user.id:
        raise CommerceError(
            403,
            {"code": "CONFIRMATION_CROSS_USER", "message": "Confirmation belongs to another user."},
        )
    now = utcnow()
    expires_at = confirmation.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=now.tzinfo)
    if confirmation.consumed_at is not None:
        raise _error(409, "CONFIRMATION_REPLAYED", "Confirmation ID was already used.")
    if expires_at <= now:
        raise _error(410, "CONFIRMATION_EXPIRED", "Confirmation ID has expired.")
    return confirmation


@_rollback_on_commerce_error
def place_order(
    db: Session,
    user: User,
    confirmation_id: str,
    *,
    idempotency_key: str | None = None,
    additional_approval_id: str | None = None,
    approval_policy: HighValueApprovalPolicy | None = None,
) -> dict:
    confirmation = _owned_confirmation(db, user, confirmation_id)
    cart = get_or_create_cart(db, user, lock=True)
    if confirmation.cart_version != cart.version:
        raise _error(409, "CART_MODIFIED", "The cart changed after preview.")
    profile = db.scalar(
        select(UserProfile).where(UserProfile.user_id == user.id).with_for_update()
    )
    if profile is None or confirmation.cart_fingerprint != cart_fingerprint(cart, profile):
        raise _error(409, "CART_MODIFIED", "The cart or profile changed after preview.")
    rows = validate_checkout_cart(db, user, cart, lock=True)
    subtotal = sum((dish.price * item.quantity for item, dish in rows), Decimal("0"))
    if subtotal != confirmation.total:
        raise _error(409, "ORDER_TOTAL_CHANGED", "The order total changed after preview.")
    if confirmation.requires_additional_confirmation:
        if approval_policy is not None:
            approval_policy.require_explicit_user_approval(user, confirmation)
        elif (
            not additional_approval_id
            or not confirmation.additional_approval_id
            or not secrets.compare_digest(
                additional_approval_id,
                confirmation.additional_approval_id,
            )
        ):
            raise CommerceError(
                428,
                {
                    "code": "ADDITIONAL_APPROVAL_REQUIRED",
                    "message": "Orders above ₹2,000 require additional explicit approval.",
                },
            )
    if idempotency_key:
        existing = db.scalar(
            select(Order).where(Order.idempotency_key == idempotency_key)
        )
        if existing is not None:
            if existing.user_id != user.id:
                raise CommerceError(403, "Idempotency key belongs to another user.")
            return _order_response(db, existing)
    order_key = idempotency_key or f"confirmation:{confirmation.confirmation_id}"
    now = utcnow()
    overall_eta = cart_delivery_estimates(db, cart, profile)[1]
    claimed = db.execute(
        update(Confirmation)
        .where(Confirmation.id == confirmation.id, Confirmation.consumed_at.is_(None))
        .values(consumed_at=now)
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        db.rollback()
        raise _error(409, "CONFIRMATION_REPLAYED", "Confirmation ID was already used.")
    try:
        order = Order(
            user_id=user.id,
            status="PLACED",
            subtotal=subtotal,
            delivery_fee=Decimal("0"),
            total=subtotal,
            delivery_address=confirmation.delivery_address,
            expected_delivery_at=now + timedelta(minutes=overall_eta["eta_minutes"]),
            status_updated_at=now,
            idempotency_key=order_key,
        )
        db.add(order)
        db.flush()
        for item, dish in rows:
            restaurant = dish.restaurant
            db.add(
                OrderItem(
                    order_id=order.id,
                    dish_id=dish.id,
                    dish_name=dish.name,
                    restaurant_id_snapshot=dish.restaurant_id,
                    restaurant_name=restaurant.name if restaurant else None,
                    quantity=item.quantity,
                    unit_price=dish.price,
                )
            )
        for item in list(cart.items):
            db.delete(item)
        cart.version += 1
        cart.restrictions = {}
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        existing = db.scalar(select(Order).where(Order.idempotency_key == order_key))
        if existing is not None and existing.user_id == user.id:
            return _order_response(db, existing)
        raise _error(
            409,
            "ORDER_CONCURRENT_DUPLICATE",
            "Order could not be placed because of a concurrent duplicate request.",
        ) from exc
    db.refresh(order)
    return _order_response(db, order)


@_rollback_on_commerce_error
def list_orders(db: Session, user: User) -> dict:
    orders = list(
        db.scalars(
            select(Order)
            .where(Order.user_id == user.id)
            .order_by(Order.created_at.desc())
        )
    )
    return {"items": [_order_response(db, order) for order in orders], "total": len(orders)}


@_rollback_on_commerce_error
def track_order(db: Session, user: User, order_id: int) -> dict:
    order = db.get(Order, order_id)
    if order is None:
        raise CommerceError(404, "Order not found")
    if order.user_id != user.id:
        raise CommerceError(403, "Order belongs to another user")
    return _order_response(db, order)


@_rollback_on_commerce_error
def cancel_order(db: Session, user: User, order_id: int) -> dict:
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if order is None:
        raise CommerceError(404, "Order not found")
    if order.user_id != user.id:
        raise CommerceError(403, "Order belongs to another user")
    _refresh_order_status(db, order)
    if order.status not in {"PLACED", "ACCEPTED"}:
        raise CommerceError(
            409,
            {
                "code": "CANCELLATION_NOT_ALLOWED",
                "message": "Only PLACED or ACCEPTED orders can be cancelled.",
            },
        )
    order.status = "CANCELLED"
    order.status_updated_at = utcnow()
    db.commit()
    db.refresh(order)
    return _order_response(db, order)

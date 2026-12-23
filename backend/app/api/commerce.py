from decimal import Decimal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from jwt import InvalidTokenError
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.security import decode_access_token
from app.database import get_db
from app.models import User
from app.schemas.commerce import (
    CartItemRequest,
    CartQuantityRequest,
    PlaceOrderRequest,
)
from app.services import commerce
from app.services.errors import CommerceError


router = APIRouter(prefix="/api", tags=["Commerce"])


def _invoke(db: Session, operation, *args, **kwargs):
    try:
        return operation(*args, **kwargs)
    except CommerceError as exc:
        db.rollback()
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.detail,
        ) from exc


def _get_optional_user(
    authorization: str | None,
    db: Session,
) -> User | None:
    if not authorization:
        return None
    if not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
        )
    try:
        payload = decode_access_token(authorization.split(" ", 1)[1].strip())
        user = db.get(User, int(payload["sub"]))
    except (InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
        )
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
        )
    return user


@router.get("/restaurants")
@router.get("/restaurants/search")
def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    rating: Decimal | None = Query(default=None, ge=0, le=5),
    diet: str | None = None,
    jain_friendly: bool | None = None,
    allergens: list[str] | None = Query(default=None),
    min_price: Decimal | None = Query(default=None, ge=0),
    max_price: Decimal | None = Query(default=None, ge=0),
    spice_level: int | None = Query(default=None, ge=0, le=5),
    max_prep_minutes: int | None = Query(default=None, ge=0),
    max_eta: int | None = Query(default=None, ge=0),
    available: bool | None = None,
    latitude: float | None = Query(default=None, ge=-90, le=90),
    longitude: float | None = Query(default=None, ge=-180, le=180),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    filters = commerce.RestaurantSearchFilters(
        city=city,
        cuisine=cuisine,
        rating=rating,
        diet=diet,
        jain_friendly=jain_friendly,
        allergens=tuple(allergens or ()),
        min_price=min_price,
        max_price=max_price,
        spice_level=spice_level,
        max_prep_minutes=max_prep_minutes,
        max_eta=max_eta,
        available=available,
        latitude=latitude,
        longitude=longitude,
        page=page,
        page_size=page_size,
    )
    return _invoke(db, commerce.search_restaurants, db, _get_optional_user(authorization, db), filters)


@router.get("/restaurants/{restaurant_id}")
def get_restaurant(restaurant_id: str, db: Session = Depends(get_db)):
    return _invoke(db, commerce.get_restaurant, db, restaurant_id)


@router.get("/restaurants/{restaurant_id}/menu")
@router.get("/restaurants/{restaurant_id}/dishes")
@router.get("/menu/{restaurant_id}")
def get_menu(
    restaurant_id: str,
    diet: str | None = None,
    jain_friendly: bool | None = None,
    allergens: list[str] | None = Query(default=None),
    max_price: Decimal | None = Query(default=None, ge=0),
    spice_level: int | None = Query(default=None, ge=0, le=5),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    filters = commerce.MenuFilters(
        diet=diet,
        jain_friendly=jain_friendly,
        allergens=tuple(allergens or ()),
        max_price=max_price,
        spice_level=spice_level,
        page=page,
        page_size=page_size,
    )
    user = _get_optional_user(authorization, db)
    return _invoke(db, commerce.get_menu, db, user, restaurant_id, filters)


@router.get("/cart")
@router.get("/cart/view")
def view_cart(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _invoke(db, commerce.view_cart, db, user)


@router.post("/cart/items", status_code=status.HTTP_201_CREATED)
@router.post("/cart/items/add")
def add_cart_item(
    payload: CartItemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item_input = commerce.CartItemInput(
        dish_id=payload.dish_id,
        quantity=payload.quantity,
        additional_allergens=tuple(payload.additional_allergens),
        budget=payload.budget,
    )
    return _invoke(db, commerce.add_to_cart, db, user, item_input)


@router.patch("/cart/items/{dish_id}")
@router.put("/cart/items/{dish_id}")
def update_cart_item(
    dish_id: str,
    payload: CartQuantityRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item_input = commerce.CartItemInput(
        dish_id=dish_id,
        quantity=payload.quantity,
        additional_allergens=tuple(payload.additional_allergens),
        budget=payload.budget,
    )
    return _invoke(db, commerce.update_cart_item, db, user, dish_id, item_input)


@router.delete("/cart/items/{dish_id}")
def remove_cart_item(
    dish_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _invoke(db, commerce.remove_cart_item, db, user, dish_id)


@router.delete("/cart")
def clear_cart(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _invoke(db, commerce.clear_cart, db, user)


@router.post("/orders/preview")
def preview_order(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _invoke(db, commerce.preview_order, db, user)


@router.post("/orders/place")
def place_order(
    payload: PlaceOrderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _invoke(
        db,
        commerce.place_order,
        db,
        user,
        payload.confirmation_id,
        idempotency_key=payload.idempotency_key,
        additional_approval_id=payload.additional_approval_id,
    )


@router.get("/orders")
def list_orders(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _invoke(db, commerce.list_orders, db, user)


@router.get("/orders/{order_id}")
@router.get("/orders/{order_id}/track")
def get_order(
    order_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _invoke(db, commerce.track_order, db, user, order_id)


@router.post("/orders/{order_id}/cancel")
@router.post("/orders/{order_id}/cancelled")
def cancel_order(
    order_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _invoke(db, commerce.cancel_order, db, user, order_id)

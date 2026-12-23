from __future__ import annotations

import json
from contextlib import contextmanager
from decimal import Decimal
from typing import Any, Iterator

from mcp.server.fastmcp import Context
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import Field

from app.database import SessionLocal
from app.models import User
from app.services import commerce
from app.services.errors import CommerceError


def _detail(detail: object) -> str:
    if isinstance(detail, (dict, list)):
        return json.dumps(detail, ensure_ascii=False, separators=(",", ":"))
    return str(detail)


def _raise_mcp_error(exc: CommerceError) -> None:
    raise ToolError(_detail(exc.detail)) from exc


@contextmanager
def _authenticated_session(
    context: Context,
) -> Iterator[tuple[object, User]]:
    db = SessionLocal()
    try:
        request = context.request_context.request
        if request is None:
            raise ToolError("Authenticated MCP request context is unavailable.")
        user_id = request.scope.get("twiggy_user_id")
        if not isinstance(user_id, int):
            raise ToolError("Missing authenticated MCP user.")
        user = db.get(User, user_id)
        if user is None:
            raise ToolError("Invalid or expired access token.")
        yield db, user
    finally:
        db.close()


def register_tools(mcp) -> None:
    @mcp.tool(
        name="search_restaurants",
        description="Search official catalogue restaurants using filters and the authenticated user's stored restrictions.",
        structured_output=True,
    )
    def search_restaurants(
        city: str | None = Field(None, description="Restaurant city"),
        cuisine: str | None = Field(None, description="Cuisine name"),
        rating: float | None = Field(None, ge=0, le=5),
        diet: str | None = Field(
            None,
            description="Override filter: veg, jain, eggetarian, or nonveg",
        ),
        jain_friendly: bool | None = None,
        allergens: list[str] | None = Field(
            None,
            description="Allergen restrictions or aliases",
        ),
        budget: Decimal | None = Field(None, ge=0),
        min_price: Decimal | None = Field(None, ge=0),
        max_price: Decimal | None = Field(None, ge=0),
        spice_level: int | None = Field(None, ge=0, le=5),
        max_prep_minutes: int | None = Field(None, ge=0),
        max_eta: int | None = Field(None, ge=0),
        available: bool | None = None,
        latitude: float | None = Field(None, ge=-90, le=90),
        longitude: float | None = Field(None, ge=-180, le=180),
        page: int = Field(1, ge=1),
        page_size: int = Field(20, ge=1, le=100),
        context: Context = None,
    ) -> dict[str, Any]:
        try:
            with _authenticated_session(context) as (db, user):
                filters = commerce.RestaurantSearchFilters(
                    city=city,
                    cuisine=cuisine,
                    rating=Decimal(str(rating)) if rating is not None else None,
                    diet=diet,
                    jain_friendly=jain_friendly,
                    allergens=tuple(allergens or ()),
                    budget=budget,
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
                return commerce.search_restaurants(db, user, filters)
        except CommerceError as exc:
            _raise_mcp_error(exc)

    @mcp.tool(
        name="get_menu",
        description="Retrieve dishes for an official restaurant ID using stored and requested restrictions.",
        structured_output=True,
    )
    def get_menu(
        restaurant_id: str = Field(min_length=1, max_length=100),
        diet: str | None = None,
        jain_friendly: bool | None = None,
        allergens: list[str] | None = None,
        budget: Decimal | None = Field(None, ge=0),
        max_price: Decimal | None = Field(None, ge=0),
        spice_level: int | None = Field(None, ge=0, le=5),
        page: int = Field(1, ge=1),
        page_size: int = Field(20, ge=1, le=100),
        context: Context = None,
    ) -> dict[str, Any]:
        try:
            with _authenticated_session(context) as (db, user):
                filters = commerce.MenuFilters(
                    diet=diet,
                    jain_friendly=jain_friendly,
                    allergens=tuple(allergens or ()),
                    budget=budget,
                    max_price=max_price,
                    spice_level=spice_level,
                    page=page,
                    page_size=page_size,
                )
                return commerce.get_menu(db, user, restaurant_id, filters)
        except CommerceError as exc:
            _raise_mcp_error(exc)

    @mcp.tool(
        name="add_to_cart",
        description="Add a real dish ID and quantity to the authenticated user's cart.",
        structured_output=True,
    )
    def add_to_cart(
        dish_id: str = Field(min_length=1, max_length=100),
        quantity: int = Field(1, ge=1, le=100),
        additional_allergens: list[str] | None = None,
        budget: Decimal | None = Field(None, ge=0),
        context: Context = None,
    ) -> dict[str, Any]:
        try:
            with _authenticated_session(context) as (db, user):
                item = commerce.CartItemInput(
                    dish_id=dish_id,
                    quantity=quantity,
                    additional_allergens=tuple(additional_allergens or ()),
                    budget=budget,
                )
                return commerce.add_to_cart(db, user, item)
        except CommerceError as exc:
            _raise_mcp_error(exc)

    @mcp.tool(
        name="view_cart",
        description="View only the authenticated user's cart.",
        structured_output=True,
    )
    def view_cart(context: Context = None) -> dict[str, Any]:
        try:
            with _authenticated_session(context) as (db, user):
                return commerce.view_cart(db, user)
        except CommerceError as exc:
            _raise_mcp_error(exc)

    @mcp.tool(
        name="preview_order",
        description="Preview and create a secure, expiring confirmation without placing an order.",
        structured_output=True,
    )
    def preview_order(context: Context = None) -> dict[str, Any]:
        try:
            with _authenticated_session(context) as (db, user):
                return commerce.preview_order(db, user)
        except CommerceError as exc:
            _raise_mcp_error(exc)

    @mcp.tool(
        name="place_order",
        description="Place an order using a valid preview confirmation ID.",
        structured_output=True,
    )
    def place_order(
        confirmation_id: str = Field(min_length=1, max_length=100),
        idempotency_key: str | None = Field(None, max_length=100),
        additional_approval_id: str | None = Field(None, max_length=100),
        context: Context = None,
    ) -> dict[str, Any]:
        try:
            with _authenticated_session(context) as (db, user):
                return commerce.place_order(
                    db,
                    user,
                    confirmation_id,
                    idempotency_key=idempotency_key,
                    additional_approval_id=additional_approval_id,
                )
        except CommerceError as exc:
            _raise_mcp_error(exc)

    @mcp.tool(
        name="track_order",
        description="Track an order owned by the authenticated user.",
        structured_output=True,
    )
    def track_order(
        order_id: int = Field(gt=0),
        context: Context = None,
    ) -> dict[str, Any]:
        try:
            with _authenticated_session(context) as (db, user):
                return commerce.track_order(db, user, order_id)
        except CommerceError as exc:
            _raise_mcp_error(exc)

    @mcp.tool(
        name="cancel_order",
        description="Cancel an authenticated user's PLACED or ACCEPTED order.",
        structured_output=True,
    )
    def cancel_order(
        order_id: int = Field(gt=0),
        context: Context = None,
    ) -> dict[str, Any]:
        try:
            with _authenticated_session(context) as (db, user):
                return commerce.cancel_order(db, user, order_id)
        except CommerceError as exc:
            _raise_mcp_error(exc)

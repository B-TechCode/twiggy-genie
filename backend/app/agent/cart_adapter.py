from __future__ import annotations

import asyncio
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import quote, urlsplit, urlunsplit

import httpx

from app.agent.errors import GenieError
from app.agent.internal_http import transport_options
from app.config import LOOPBACK_HOSTS


def _commerce_error(response: httpx.Response) -> GenieError:
    try:
        payload = response.json()
    except ValueError:
        payload = None
    detail = payload.get("detail") if isinstance(payload, dict) else None
    code = detail.get("code") if isinstance(detail, dict) else None

    if code == "BUDGET_EXCEEDED":
        try:
            budget = Decimal(str(detail["budget"]))
            requested_total = Decimal(str(detail["total"]))
            excess = requested_total - budget
        except (KeyError, InvalidOperation, TypeError, ValueError):
            return GenieError(
                "BUDGET_EXCEEDED",
                "That change exceeds your budget. The original cart is unchanged.",
                response.status_code,
            )
        details = {
            "budget": f"{budget:.2f}",
            "requested_total": f"{requested_total:.2f}",
            "exceeds_by": f"{excess:.2f}",
            "cart_unchanged": "true",
        }
        return GenieError(
            "BUDGET_EXCEEDED",
            (
                f"That change would bring the cart to ₹{requested_total:,.2f}, "
                f"which is ₹{excess:,.2f} over your ₹{budget:,.2f} budget. "
                "Your original cart is unchanged. Reduce the quantity or choose a "
                "lower-priced dish."
            ),
            response.status_code,
            details,
        )

    safe_errors = {
        "DIET_RESTRICTION": (
            "That change conflicts with your saved dietary restriction. "
            "Your original cart is unchanged."
        ),
        "ALLERGEN_RESTRICTION": (
            "That change conflicts with your saved allergen restrictions. "
            "Your original cart is unchanged."
        ),
        "DISH_UNAVAILABLE": (
            "That dish is no longer available. Your original cart is unchanged."
        ),
        "RESTAURANT_CLOSED": (
            "The restaurant is no longer accepting orders. Your original cart is unchanged."
        ),
    }
    if code in safe_errors:
        details: dict[str, str] | None = None
        if code == "ALLERGEN_RESTRICTION":
            allergens = detail.get("allergens")
            if isinstance(allergens, list):
                details = {"allergens": ", ".join(map(str, allergens))}
        return GenieError(
            code,
            safe_errors[code],
            response.status_code,
            details,
        )

    return GenieError(
        "CART_OPERATION_REJECTED",
        "The cart change was rejected. Your original cart is unchanged.",
        response.status_code if response.status_code < 500 else 502,
    )


class AuthenticatedCartAdapter:
    """Uses the existing REST cart update/removal routes, not new MCP tools."""

    def __init__(
        self,
        mcp_server_url: str,
        bearer_token: str,
        timeout_seconds: float,
        *,
        in_process: bool = False,
    ) -> None:
        self._in_process = in_process
        parsed = urlsplit(mcp_server_url)
        self._trust_env = parsed.hostname not in LOOPBACK_HOSTS
        self._api_root = urlunsplit(
            (parsed.scheme, parsed.netloc, "", "", "")
        ).rstrip("/") + "/api"
        self._headers = {"Authorization": f"Bearer {bearer_token}"}
        self._timeout_seconds = timeout_seconds

    async def update_quantity(
        self,
        dish_id: str,
        quantity: int,
        *,
        allergens: list[str],
        budget: str | None,
    ) -> dict[str, Any]:
        if not 1 <= quantity <= 100:
            raise GenieError("INVALID_QUANTITY", "Quantity must be between 1 and 100.", 422)
        return await self._request(
            "PUT",
            f"/cart/items/{quote(dish_id, safe='')}",
            {
                "quantity": quantity,
                "additional_allergens": allergens,
                "budget": budget,
            },
        )

    async def remove_item(self, dish_id: str) -> dict[str, Any]:
        return await self._request(
            "DELETE",
            f"/cart/items/{quote(dish_id, safe='')}",
        )

    async def _request(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        try:
            # ASGI transport has no socket timeout, so bound the request explicitly.
            async with asyncio.timeout(self._timeout_seconds), httpx.AsyncClient(
                **transport_options(self._api_root, self._in_process),
                trust_env=self._trust_env,
                headers=self._headers,
                timeout=self._timeout_seconds,
                follow_redirects=False,
            ) as client:
                response = await client.request(
                    method,
                    self._api_root + path,
                    json=payload,
                )
        except (TimeoutError, httpx.HTTPError) as exc:
            raise GenieError(
                "CART_OPERATION_FAILED",
                "The cart could not be updated. Please check it before continuing.",
                502,
            ) from exc
        if response.is_error:
            raise _commerce_error(response)
        try:
            result = response.json()
        except ValueError as exc:
            raise GenieError(
                "CART_INVALID_RESPONSE",
                "The cart service returned an invalid response.",
                502,
            ) from exc
        if not isinstance(result, dict):
            raise GenieError(
                "CART_INVALID_RESPONSE",
                "The cart service returned an invalid response.",
                502,
            )
        return result

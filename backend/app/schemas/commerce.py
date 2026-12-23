from decimal import Decimal
from pydantic import BaseModel, Field


class CartItemRequest(BaseModel):
    dish_id: str = Field(min_length=1, max_length=100)
    quantity: int = Field(default=1, ge=1, le=100)
    additional_allergens: list[str] = Field(default_factory=list)
    budget: Decimal | None = Field(default=None, ge=0)


class CartQuantityRequest(BaseModel):
    quantity: int = Field(ge=1, le=100)
    additional_allergens: list[str] = Field(default_factory=list)
    budget: Decimal | None = Field(default=None, ge=0)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(min_length=1, max_length=100)
    idempotency_key: str | None = Field(default=None, max_length=100)
    additional_approval_id: str | None = Field(default=None, max_length=100)

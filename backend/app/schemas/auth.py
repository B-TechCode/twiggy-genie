from decimal import Decimal
from pydantic import BaseModel, EmailStr, Field, field_validator


DIET_VALUES = ("veg", "jain", "eggetarian", "nonveg")
CITY_VALUES = ("Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune")


def _validate_city(value: str) -> str:
    city = value.strip()
    if city not in CITY_VALUES:
        raise ValueError(f"city must be one of: {', '.join(CITY_VALUES)}")
    return city


def _validate_allergens(values: list[str] | None) -> list[str] | None:
    if values is None:
        return None
    if len(values) > 50:
        raise ValueError("at most 50 allergen values are allowed")
    cleaned = [value.strip() for value in values]
    if any(not value or len(value) > 64 for value in cleaned):
        raise ValueError("allergens must be non-empty strings of at most 64 characters")
    return cleaned


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: str | None = Field(default=None, max_length=200)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    token: str


class EvaluationTokenRequest(BaseModel):
    diet: str
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(min_length=1, max_length=100)
    budget: Decimal | None = Field(default=None, ge=0)

    @field_validator("diet")
    @classmethod
    def validate_diet(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in DIET_VALUES:
            raise ValueError("diet must be one of: veg, jain, eggetarian, nonveg")
        return normalized

    @field_validator("city")
    @classmethod
    def validate_city(cls, value: str) -> str:
        return _validate_city(value)

    @field_validator("allergens")
    @classmethod
    def validate_allergen_inputs(cls, values: list[str]) -> list[str]:
        return _validate_allergens(values) or []


class UserProfileResponse(BaseModel):
    name: str | None = None
    delivery_address: str | None = None
    city: str | None = None
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    diet: str
    allergens: list[str] = Field(default_factory=list)
    default_budget: Decimal | None = None


class UserProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, max_length=200)
    delivery_address: str | None = Field(default=None, max_length=2000)
    city: str | None = Field(default=None, max_length=100)
    latitude: Decimal | None = Field(default=None, ge=-90, le=90)
    longitude: Decimal | None = Field(default=None, ge=-180, le=180)
    diet: str | None = None
    allergens: list[str] | None = None
    default_budget: Decimal | None = Field(default=None, ge=0)

    @field_validator("diet")
    @classmethod
    def validate_diet(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip().lower()
        if normalized not in DIET_VALUES:
            raise ValueError("diet must be one of: veg, jain, eggetarian, nonveg")
        return normalized

    @field_validator("city")
    @classmethod
    def validate_city(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_city(value)

    @field_validator("allergens")
    @classmethod
    def validate_allergen_inputs(
        cls,
        values: list[str] | None,
    ) -> list[str] | None:
        return _validate_allergens(values)


class UserResponse(BaseModel):
    id: int
    email: str | None = None
    is_evaluation_user: bool

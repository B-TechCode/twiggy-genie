from decimal import Decimal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.security import create_access_token, hash_password, verify_password
from app.database import get_db
from app.guardrails.safety import normalize_allergens
from app.utils.datetime import utcnow
from app.models import Cart, Confirmation, User, UserProfile
from app.schemas.auth import (
    EvaluationTokenRequest,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UserProfileUpdateRequest,
)


router = APIRouter(prefix="/api", tags=["Authentication"])

SUPPORTED_CITIES = {
    "Bengaluru": (Decimal("12.9716"), Decimal("77.5946")),
    "Mumbai": (Decimal("19.0760"), Decimal("72.8777")),
    "Delhi": (Decimal("28.6139"), Decimal("77.2090")),
    "Hyderabad": (Decimal("17.3850"), Decimal("78.4867")),
    "Chennai": (Decimal("13.0827"), Decimal("80.2707")),
    "Pune": (Decimal("18.5204"), Decimal("73.8567")),
}

def serialize_profile(profile: UserProfile) -> dict:
    return {
        "name": profile.name,
        "delivery_address": profile.delivery_address,
        "city": profile.city,
        "latitude": profile.latitude,
        "longitude": profile.longitude,
        "diet": profile.diet,
        "allergens": normalize_allergens(profile.allergens),
        "default_budget": profile.default_budget,
    }


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    existing = db.scalar(select(User).where(User.email == email))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists.",
        )
    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        is_evaluation_user=False,
    )
    user.profile = UserProfile(
        name=payload.name,
        diet="veg",
        allergens=[],
    )
    user.cart = Cart(version=1)
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists.",
        )
    db.refresh(user)
    return {
        "access_token": create_access_token(str(user.id)),
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "is_evaluation_user": user.is_evaluation_user,
        },
    }


@router.post("/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if (
        user is None
        or user.password_hash is None
        or not verify_password(user.password_hash, payload.password)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
        )
    return {
        "access_token": create_access_token(str(user.id)),
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "is_evaluation_user": user.is_evaluation_user,
        },
    }


@router.get("/auth/me")
def authenticated_user(user: User = Depends(get_current_user)):
    return {
        "id": user.id,
        "email": user.email,
        "is_evaluation_user": user.is_evaluation_user,
    }


@router.get("/users/me/profile")
@router.get("/profile")
@router.get("/profile/me")
def get_profile(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = user.profile
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    return serialize_profile(profile)


@router.put("/users/me/profile")
@router.patch("/users/me/profile")
@router.put("/profile")
@router.patch("/profile")
def update_profile(
    payload: UserProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.scalar(
        select(UserProfile)
        .where(UserProfile.user_id == user.id)
        .with_for_update()
    )
    if profile is None:
        profile = UserProfile(user_id=user.id)
        db.add(profile)

    relevant_fields = {
        "diet",
        "allergens",
        "delivery_address",
        "city",
        "latitude",
        "longitude",
        "default_budget",
    }
    update_values = payload.model_dump(exclude_unset=True)
    changed_relevant = any(field in update_values for field in relevant_fields)
    if "allergens" in update_values:
        update_values["allergens"] = normalize_allergens(update_values["allergens"])
    if "city" in update_values and update_values["city"]:
        update_values["city"] = update_values["city"].strip()
        if update_values["city"] not in SUPPORTED_CITIES:
            raise HTTPException(
                status_code=422,
                detail=f"city must be one of: {', '.join(SUPPORTED_CITIES)}",
            )
    resulting_latitude = update_values.get("latitude", profile.latitude)
    resulting_longitude = update_values.get("longitude", profile.longitude)
    if (resulting_latitude is None) != (resulting_longitude is None):
        raise HTTPException(
            status_code=422,
            detail="Latitude and longitude must be provided or cleared together.",
        )
    for field, value in update_values.items():
        setattr(profile, field, value)

    if changed_relevant:
        now = utcnow()
        db.query(Confirmation).filter(
            Confirmation.user_id == user.id,
            Confirmation.consumed_at.is_(None),
        ).update({"expires_at": now, "consumed_at": now})

    db.commit()
    db.refresh(profile)
    return serialize_profile(profile)


@router.post("/eval/token")
def evaluation_token(
    payload: EvaluationTokenRequest,
    db: Session = Depends(get_db),
):
    city = payload.city.strip()
    if city not in SUPPORTED_CITIES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"city must be one of: {', '.join(SUPPORTED_CITIES)}",
        )
    latitude, longitude = SUPPORTED_CITIES[city]
    allergens = normalize_allergens(payload.allergens)
    user = User(
        email=f"eval-{uuid4().hex}@twiggy.local",
        password_hash=None,
        is_evaluation_user=True,
    )
    user.profile = UserProfile(
        name="Evaluation User",
        delivery_address=f"{city} evaluation fallback location",
        city=city,
        latitude=latitude,
        longitude=longitude,
        diet=payload.diet,
        allergens=allergens,
        default_budget=payload.budget,
    )
    user.cart = Cart(version=1)
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"token": create_access_token(str(user.id))}

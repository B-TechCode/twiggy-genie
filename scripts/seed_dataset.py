from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, engine
from app.models import Dish, Restaurant


DATA_DIR = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "twiggy_genie_v1"
    / "twiggy_genie_v1"
)


def load_json(name: str) -> list[dict]:
    path = DATA_DIR / name
    if not path.exists():
        raise FileNotFoundError(
            f"Official dataset file missing: {path}. "
            "Download and extract the approved dataset under data/."
        )
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def normalize_allergens(values: list[str] | None) -> list[str]:
    aliases = {
        "peanuts": "peanut",
        "groundnut": "peanut",
        "shell_fish": "shellfish",
        "nuts": "tree_nut",
        "milk": "dairy",
    }
    normalized: set[str] = set()
    for value in values or []:
        token = aliases.get(value.strip().lower(), value.strip().lower())
        token = token.replace("-", "_").replace(" ", "_")
        normalized.add(token)
    return sorted(normalized)


def seed_restaurants(db: Session, records: list[dict]) -> int:
    count = 0
    for record in records:
        restaurant = db.get(Restaurant, str(record["id"]))
        if restaurant is None:
            restaurant = Restaurant(id=str(record["id"]))
            db.add(restaurant)
        restaurant.name = str(record["name"])
        restaurant.city = str(record["city"])
        restaurant.address = record.get("open_hours")
        restaurant.latitude = Decimal(str(record["lat"])) if record.get("lat") is not None else None
        restaurant.longitude = Decimal(str(record["lng"])) if record.get("lng") is not None else None
        restaurant.cuisines = [str(record["cuisine"])]
        restaurant.rating = Decimal(str(record["rating"])) if record.get("rating") is not None else None
        restaurant.availability = {
            "open_hours": record.get("open_hours"),
            "is_open": bool(record.get("is_open")),
            "price_band": record.get("price_band"),
        }
        restaurant.is_available = bool(record.get("is_open"))
        restaurant.raw_data = record
        count += 1
    return count


def seed_dishes(db: Session, records: list[dict]) -> int:
    count = 0
    for record in records:
        dish = db.get(Dish, str(record["id"]))
        if dish is None:
            dish = Dish(id=str(record["id"]))
            db.add(dish)
        dish.restaurant_id = str(record["restaurant_id"])
        dish.name = str(record["name"])
        dish.price = Decimal(str(record["price"]))
        dish.dietary_category = str(record["veg_type"])
        dish.category = "jain" if record.get("jain_friendly") else None
        dish.spice_level = str(record["spice_level"])
        dish.allergens = normalize_allergens(record.get("allergens"))
        dish.prep_minutes = int(record["prep_minutes"])
        dish.rating = Decimal(str(record["rating"])) if record.get("rating") is not None else None
        dish.is_available = True
        dish.raw_data = record
        count += 1
    return count


def main() -> None:
    Base.metadata.create_all(bind=engine)
    restaurants = load_json("restaurants.json")
    dishes = load_json("dishes.json")
    with SessionLocal() as db:
        try:
            restaurant_count = seed_restaurants(db, restaurants)
            dish_count = seed_dishes(db, dishes)
            db.commit()
        except Exception:
            db.rollback()
            raise
        print(
            f"Seeded {restaurant_count} restaurants and {dish_count} dishes "
            "from the official dataset."
        )


if __name__ == "__main__":
    main()

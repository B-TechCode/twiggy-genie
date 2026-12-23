import json
import sqlite3
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy import text

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database import Base, engine
from app.config import get_settings
import app.models
from app.main import app
from app.models import Cart, Dish, Restaurant, User


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = (
    REPOSITORY_ROOT
    / "data"
    / "twiggy_genie_v1"
    / "twiggy_genie_v1"
)


def test_existing_fastapi_endpoints():
    client = TestClient(app)
    assert client.get("/").status_code == 200
    assert client.get("/").json()["docs"] == "/docs"
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/health").json()["status"] == "healthy"


def test_settings_loads_safe_defaults():
    settings = get_settings()
    assert settings.confirmation_ttl_seconds == 300
    assert settings.delivery_speed_kmh > 0


def test_database_schema_is_created(tmp_path):
    test_engine = create_engine(f"sqlite:///{(tmp_path / 'schema.db').as_posix()}")
    Base.metadata.create_all(bind=test_engine)
    table_names = set(inspect(test_engine).get_table_names())
    expected = {
        "users",
        "user_profiles",
        "restaurants",
        "dishes",
        "carts",
        "cart_items",
        "orders",
        "order_items",
        "confirmations",
        "conversation_states",
    }
    assert expected.issubset(table_names)


def test_sqlite_foreign_keys_are_enabled():
    if engine.dialect.name != "sqlite":
        pytest.skip("SQLite-specific foreign-key enforcement check")
    with engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1


def test_sqlite_foreign_key_constraint_rejects_orphan_cart():
    if engine.dialect.name != "sqlite":
        pytest.skip("SQLite-specific foreign-key enforcement check")
    connection = engine.connect()
    transaction = connection.begin()
    try:
        with pytest.raises(IntegrityError):
            connection.execute(
                text(
                    "INSERT INTO carts "
                    "(user_id, version, restrictions, created_at, updated_at) "
                    "VALUES (-987654321, 1, '{}', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                )
            )
    finally:
        transaction.rollback()
        connection.close()


def test_official_dataset_counts_and_ids():
    restaurants = json.loads((DATA_DIR / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8"))
    intents = json.loads((DATA_DIR / "intents.json").read_text(encoding="utf-8"))

    assert len(restaurants) == 120
    assert len(dishes) == 3000
    assert len(intents) == 40

    restaurant_ids = {record["id"] for record in restaurants}
    dish_ids = {record["id"] for record in dishes}
    assert len(restaurant_ids) == 120
    assert len(dish_ids) == 3000
    assert restaurant_ids == {f"R{i:03d}" for i in range(1, 121)}
    assert dish_ids == {f"D{i:04d}" for i in range(1, 3001)}


def test_official_dataset_required_fields():
    restaurants = json.loads((DATA_DIR / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8"))
    intents = json.loads((DATA_DIR / "intents.json").read_text(encoding="utf-8"))

    assert set(restaurants[0]) >= {
        "id", "name", "city", "description", "lat", "lng", "rating",
        "open_hours", "is_open", "cuisine", "price_band",
    }
    assert set(dishes[0]) >= {
        "id", "restaurant_id", "name", "veg_type", "jain_friendly",
        "spice_level", "allergens", "price", "prep_minutes", "rating",
    }
    assert all(
        set(intent["profile"]) >= {"diet", "allergens", "city"}
        for intent in intents
    )
    assert all(set(intent) >= {"id", "profile", "text", "expect"} for intent in intents)


def test_seeding_is_idempotent_on_isolated_database(tmp_path):
    if str(REPOSITORY_ROOT) not in sys.path:
        sys.path.insert(0, str(REPOSITORY_ROOT))
    from scripts.seed_dataset import (
        load_json,
        seed_dishes,
        seed_restaurants,
    )

    db_path = tmp_path / "phase1_seed.db"
    test_engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=test_engine)
    restaurants = load_json("restaurants.json")
    dishes = load_json("dishes.json")

    with Session(test_engine) as db:
        assert seed_restaurants(db, restaurants) == 120
        assert seed_dishes(db, dishes) == 3000
        db.commit()
    with Session(test_engine) as db:
        assert seed_restaurants(db, restaurants) == 120
        assert seed_dishes(db, dishes) == 3000
        db.commit()

    with sqlite3.connect(db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM restaurants").fetchone()[0] == 120
        assert connection.execute("SELECT COUNT(*) FROM dishes").fetchone()[0] == 3000


def test_cart_version_must_be_positive_on_isolated_database(tmp_path):
    test_engine = create_engine(
        f"sqlite:///{tmp_path.as_posix()}/constraints.db",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=test_engine)

    with Session(test_engine) as db:
        db.add(User(email=None))
        db.flush()
        user_id = db.query(User).filter_by(email=None).first().id
        db.add(Cart(user_id=user_id, version=0))
        with pytest.raises(IntegrityError):
            db.commit()

from decimal import Decimal
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import TimestampMixin


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str | None] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    is_evaluation_user: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    profile: Mapped["UserProfile"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    cart: Mapped["Cart"] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    orders: Mapped[list["Order"]] = relationship(back_populates="user")
    confirmations: Mapped[list["Confirmation"]] = relationship(
        back_populates="user"
    )


class UserProfile(Base, TimestampMixin):
    __tablename__ = "user_profiles"
    __table_args__ = (
        CheckConstraint(
            "diet IN ('veg', 'jain', 'eggetarian', 'nonveg')",
            name="ck_user_profile_diet",
        ),
        CheckConstraint(
            "default_budget IS NULL OR default_budget >= 0",
            name="ck_user_profile_default_budget_nonnegative",
        ),
        CheckConstraint(
            "latitude IS NULL OR (latitude >= -90 AND latitude <= 90)",
            name="ck_user_profile_latitude",
        ),
        CheckConstraint(
            "longitude IS NULL OR (longitude >= -180 AND longitude <= 180)",
            name="ck_user_profile_longitude",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True
    )
    name: Mapped[str | None] = mapped_column(String(200))
    delivery_address: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str | None] = mapped_column(String(100), index=True)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    diet: Mapped[str] = mapped_column(String(20), default="veg", nullable=False)
    allergens: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    default_budget: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    user: Mapped["User"] = relationship(back_populates="profile")


class Restaurant(Base, TimestampMixin):
    __tablename__ = "restaurants"
    __table_args__ = (
        CheckConstraint(
            "rating IS NULL OR (rating >= 0 AND rating <= 5)",
            name="ck_restaurant_rating",
        ),
        CheckConstraint(
            "latitude IS NULL OR (latitude >= -90 AND latitude <= 90)",
            name="ck_restaurant_latitude",
        ),
        CheckConstraint(
            "longitude IS NULL OR (longitude >= -180 AND longitude <= 180)",
            name="ck_restaurant_longitude",
        ),
    )

    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text)
    address: Mapped[str | None] = mapped_column(Text)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    cuisines: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    rating: Mapped[Decimal | None] = mapped_column(Numeric(3, 2), index=True)
    preparation_time_minutes: Mapped[int | None] = mapped_column(Integer)
    availability: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    is_available: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False, index=True
    )
    raw_data: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    dishes: Mapped[list["Dish"]] = relationship(back_populates="restaurant")


class Dish(Base, TimestampMixin):
    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint("price >= 0", name="ck_dish_price_nonnegative"),
        CheckConstraint(
            "prep_minutes IS NULL OR prep_minutes >= 0",
            name="ck_dish_prep_minutes_nonnegative",
        ),
        CheckConstraint(
            "rating IS NULL OR (rating >= 0 AND rating <= 5)",
            name="ck_dish_rating",
        ),
    )

    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(
        ForeignKey("restaurants.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    cuisine: Mapped[str | None] = mapped_column(String(100), index=True)
    category: Mapped[str | None] = mapped_column(String(100), index=True)
    dietary_category: Mapped[str | None] = mapped_column(String(100), index=True)
    jain_friendly: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, index=True
    )
    allergens: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    spice_level: Mapped[str | None] = mapped_column(String(50), index=True)
    prep_minutes: Mapped[int | None] = mapped_column(Integer)
    rating: Mapped[Decimal | None] = mapped_column(Numeric(3, 2), index=True)
    is_available: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False, index=True
    )
    raw_data: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    restaurant: Mapped["Restaurant"] = relationship(back_populates="dishes")


class Cart(Base, TimestampMixin):
    __tablename__ = "carts"
    __table_args__ = (
        CheckConstraint("version >= 1", name="ck_cart_version_positive"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    restrictions: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    user: Mapped["User"] = relationship(back_populates="cart")
    items: Mapped[list["CartItem"]] = relationship(
        back_populates="cart", cascade="all, delete-orphan"
    )


class CartItem(Base, TimestampMixin):
    __tablename__ = "cart_items"
    __table_args__ = (
        UniqueConstraint("cart_id", "dish_id", name="uq_cart_dish"),
        CheckConstraint("quantity > 0", name="ck_cart_item_quantity_positive"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cart_id: Mapped[int] = mapped_column(
        ForeignKey("carts.id", ondelete="CASCADE"), index=True
    )
    dish_id: Mapped[str] = mapped_column(
        ForeignKey("dishes.id", ondelete="RESTRICT"), index=True
    )
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    cart: Mapped["Cart"] = relationship(back_populates="items")
    dish: Mapped["Dish"] = relationship()


class Order(Base, TimestampMixin):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PLACED', 'ACCEPTED', 'PREPARING', "
            "'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED')",
            name="ck_order_status",
        ),
        CheckConstraint("subtotal >= 0", name="ck_order_subtotal_nonnegative"),
        CheckConstraint(
            "delivery_fee >= 0", name="ck_order_delivery_fee_nonnegative"
        ),
        CheckConstraint("total >= 0", name="ck_order_total_nonnegative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[str] = mapped_column(
        String(30), default="PLACED", nullable=False, index=True
    )
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    delivery_fee: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=Decimal("0"), nullable=False
    )
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    delivery_address: Mapped[str] = mapped_column(Text, nullable=False)
    expected_delivery_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=datetime.utcnow,
        server_default=func.now(),
        nullable=False,
    )
    idempotency_key: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False
    )
    user: Mapped["User"] = relationship(back_populates="orders")
    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )


class OrderItem(Base, TimestampMixin):
    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_order_item_quantity_positive"),
        CheckConstraint(
            "unit_price >= 0", name="ck_order_item_unit_price_nonnegative"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), index=True
    )
    dish_id: Mapped[str] = mapped_column(
        ForeignKey("dishes.id", ondelete="RESTRICT"), index=True
    )
    dish_name: Mapped[str | None] = mapped_column(String(300))
    restaurant_id_snapshot: Mapped[str | None] = mapped_column(String(100))
    restaurant_name: Mapped[str | None] = mapped_column(String(300))
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    order: Mapped["Order"] = relationship(back_populates="items")
    dish: Mapped["Dish"] = relationship()


class Confirmation(Base, TimestampMixin):
    __tablename__ = "confirmations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    confirmation_id: Mapped[str] = mapped_column(
        String(100), unique=True, index=True, nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    cart_version: Mapped[int] = mapped_column(Integer, nullable=False)
    cart_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    delivery_address: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    requires_additional_confirmation: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    additional_approval_id: Mapped[str | None] = mapped_column(
        String(100), unique=True, index=True
    )
    user: Mapped["User"] = relationship(back_populates="confirmations")


class ConversationState(Base, TimestampMixin):
    __tablename__ = "conversation_states"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True
    )
    state: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)


class Conversation(Base, TimestampMixin):
    __tablename__ = "conversations"
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_conversation_id_user"),
        CheckConstraint("version >= 1", name="ck_conversation_version_positive"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str | None] = mapped_column(String(160))
    state: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    processing_token: Mapped[str | None] = mapped_column(String(36))
    processing_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )


class ChatMessage(Base, TimestampMixin):
    __tablename__ = "chat_messages"
    __table_args__ = (
        ForeignKeyConstraint(
            ["conversation_id", "user_id"],
            ["conversations.id", "conversations.user_id"],
            ondelete="CASCADE",
            name="fk_chat_message_owned_conversation",
        ),
        CheckConstraint(
            "role IN ('user', 'assistant', 'tool')",
            name="ck_chat_message_role",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    conversation_id: Mapped[str] = mapped_column(String(36), nullable=False)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    tool_name: Mapped[str | None] = mapped_column(String(100))
    tool_call_id: Mapped[str | None] = mapped_column(String(100))
    tool_data: Mapped[dict | None] = mapped_column(JSON)


class OrderApproval(Base, TimestampMixin):
    __tablename__ = "order_approvals"
    __table_args__ = (
        ForeignKeyConstraint(
            ["conversation_id", "user_id"],
            ["conversations.id", "conversations.user_id"],
            ondelete="CASCADE",
            name="fk_order_approval_owned_conversation",
        ),
        CheckConstraint(
            "status IN ('WAITING_APPROVAL', 'WAITING_SECOND_APPROVAL', "
            "'PLACING', 'PLACED', 'UNKNOWN', 'INVALIDATED', 'EXPIRED', 'REJECTED')",
            name="ck_order_approval_status",
        ),
        CheckConstraint("amount >= 0", name="ck_order_approval_amount_nonnegative"),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(String(36), nullable=False)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(32), default="WAITING_APPROVAL", nullable=False, index=True
    )
    confirmation_id: Mapped[str] = mapped_column(String(100), nullable=False)
    additional_approval_id: Mapped[str | None] = mapped_column(String(100))
    cart_version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    idempotency_key: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False
    )
    order_id: Mapped[int | None] = mapped_column(
        ForeignKey("orders.id", ondelete="SET NULL")
    )
    first_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    second_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

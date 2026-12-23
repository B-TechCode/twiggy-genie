"""add separate large-order approval and order snapshots

Revision ID: 714be8fc12a1
Revises: 6f4dc2a1b8e0
Create Date: 2026-12-23
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "714be8fc12a1"
down_revision: Union[str, Sequence[str], None] = "6f4dc2a1b8e0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "confirmations",
        sa.Column("additional_approval_id", sa.String(length=100), nullable=True),
    )
    op.create_index(
        op.f("ix_confirmations_additional_approval_id"),
        "confirmations",
        ["additional_approval_id"],
        unique=True,
    )
    op.add_column(
        "order_items",
        sa.Column("dish_name", sa.String(length=300), nullable=True),
    )
    op.add_column(
        "order_items",
        sa.Column("restaurant_id_snapshot", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "order_items",
        sa.Column("restaurant_name", sa.String(length=300), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("order_items", "restaurant_name")
    op.drop_column("order_items", "restaurant_id_snapshot")
    op.drop_column("order_items", "dish_name")
    op.drop_index(
        op.f("ix_confirmations_additional_approval_id"),
        table_name="confirmations",
    )
    op.drop_column("confirmations", "additional_approval_id")

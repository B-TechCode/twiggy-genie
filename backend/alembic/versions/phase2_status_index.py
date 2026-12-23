"""add order status index

Revision ID: 6f4dc2a1b8e0
Revises: d9c48b027df2
Create Date: 2026-12-23
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "6f4dc2a1b8e0"
down_revision: Union[str, Sequence[str], None] = "d9c48b027df2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    indexes = {index["name"] for index in inspector.get_indexes("orders")}
    if "ix_orders_status" not in indexes:
        op.create_index(
            op.f("ix_orders_status"),
            "orders",
            ["status"],
            unique=False,
        )


def downgrade() -> None:
    pass

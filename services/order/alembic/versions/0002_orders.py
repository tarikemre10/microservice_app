"""orders, order_line_items ve restoran menüsü kopyası tabloları

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamp(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "orders",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("consumer_id", sa.String(36), nullable=False),
        sa.Column("restaurant_id", sa.String(36), nullable=False),
        sa.Column("restaurant_name", sa.String(255), nullable=False),
        sa.Column("state", sa.String(32), nullable=False),
        sa.Column("delivery_address", sa.String(500), nullable=False),
        sa.Column("total", sa.Numeric(10, 2), nullable=False),
        sa.Column("card_last4", sa.String(4), nullable=False),
        sa.Column("rejection_reason", sa.String(64)),
        sa.Column("idempotency_key", sa.String(100)),
        _timestamp("created_at"),
        _timestamp("updated_at"),
        sa.UniqueConstraint("consumer_id", "idempotency_key", name="uq_orders_idempotency"),
    )
    op.create_index("ix_orders_consumer_id", "orders", ["consumer_id"])
    op.create_table(
        "order_line_items",
        sa.Column(
            "order_id",
            sa.String(36),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("menu_item_id", sa.String(36), primary_key=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("price", sa.Numeric(10, 2), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
    )
    op.create_table(
        "order_restaurants",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("minimum_order_amount", sa.Numeric(10, 2), nullable=False),
    )
    op.create_table(
        "order_menu_items",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "restaurant_id",
            sa.String(36),
            sa.ForeignKey("order_restaurants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("price", sa.Numeric(10, 2), nullable=False),
    )
    op.create_index("ix_order_menu_items_restaurant_id", "order_menu_items", ["restaurant_id"])


def downgrade() -> None:
    op.drop_table("order_menu_items")
    op.drop_table("order_restaurants")
    op.drop_table("order_line_items")
    op.drop_table("orders")

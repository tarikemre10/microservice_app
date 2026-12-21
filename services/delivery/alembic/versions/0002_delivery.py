"""couriers, deliveries ve restoran/adres kopyası tabloları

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


def _ts(name: str, nullable: bool = True, default: bool = False) -> sa.Column:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.func.now() if default else None,
        nullable=nullable,
    )


def upgrade() -> None:
    op.create_table(
        "couriers",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("available", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("current_delivery_id", sa.String(36)),
        _ts("idle_since", nullable=False, default=True),
    )
    op.create_table(
        "deliveries",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("restaurant_id", sa.String(36), nullable=False),
        sa.Column("restaurant_name", sa.String(255)),
        sa.Column("pickup_address", sa.String(500)),
        sa.Column("delivery_address", sa.String(500)),
        _ts("ready_by"),
        sa.Column("ready_for_pickup", sa.Boolean(), nullable=False),
        sa.Column("state", sa.String(32), nullable=False),
        sa.Column("courier_id", sa.String(36)),
        _ts("assigned_at"),
        _ts("picked_up_at"),
        _ts("delivered_at"),
        _ts("created_at", nullable=False, default=True),
    )
    op.create_index("ix_deliveries_state", "deliveries", ["state"])
    op.create_index("ix_deliveries_courier_id", "deliveries", ["courier_id"])
    op.create_table(
        "delivery_restaurants",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("address", sa.String(500), nullable=False),
    )
    op.create_table(
        "delivery_order_addresses",
        sa.Column("order_id", sa.String(36), primary_key=True),
        sa.Column("delivery_address", sa.String(500), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("delivery_order_addresses")
    op.drop_table("delivery_restaurants")
    op.drop_table("deliveries")
    op.drop_table("couriers")

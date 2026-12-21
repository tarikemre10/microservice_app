"""saga_instances tablosu ve orders.cancel_rejection_reason

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("cancel_rejection_reason", sa.String(64)))
    op.create_table(
        "saga_instances",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("saga_type", sa.String(32), nullable=False),
        sa.Column("order_id", sa.String(36), nullable=False),
        sa.Column("step", sa.Integer(), nullable=False),
        sa.Column("compensating", sa.Boolean(), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("expected_reply", sa.String(64)),
        sa.Column("failure_reason", sa.String(64)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_saga_instances_order_id", "saga_instances", ["order_id"])


def downgrade() -> None:
    op.drop_table("saga_instances")
    op.drop_column("orders", "cancel_rejection_reason")

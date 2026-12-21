"""saga_instances.deadline_at ve timeouts (saga zaman aşımı)

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("saga_instances", sa.Column("deadline_at", sa.DateTime(timezone=True)))
    op.add_column(
        "saga_instances",
        sa.Column("timeouts", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_index("ix_saga_instances_deadline_at", "saga_instances", ["deadline_at"])


def downgrade() -> None:
    op.drop_index("ix_saga_instances_deadline_at", "saga_instances")
    op.drop_column("saga_instances", "timeouts")
    op.drop_column("saga_instances", "deadline_at")

"""pause runs at the AI's daily limit

Additive only: nullable columns.

Revision ID: d5e6f7a8b9c1
Revises: c4d5e6f7a8b0
Create Date: 2026-12-30 15:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d5e6f7a8b9c1"
down_revision: str | Sequence[str] | None = "c4d5e6f7a8b0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for table in ("screening_runs", "benchmark_runs"):
        op.add_column(table, sa.Column("paused_reason", sa.String(), nullable=True))
        op.add_column(table, sa.Column("resume_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("benchmark_runs", sa.Column("partial", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("benchmark_runs", "partial")
    for table in ("benchmark_runs", "screening_runs"):
        op.drop_column(table, "resume_at")
        op.drop_column(table, "paused_reason")

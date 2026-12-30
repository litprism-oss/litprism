"""batch screening: run mode, Google batch jobs, check times

Additive only: new columns, all nullable or defaulted.

Revision ID: c4d5e6f7a8b0
Revises: b3c4d5e6f7a9
Create Date: 2026-12-30 12:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c4d5e6f7a8b0"
down_revision: str | Sequence[str] | None = "b3c4d5e6f7a9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for table in ("screening_runs", "benchmark_runs"):
        op.add_column(table, sa.Column("mode", sa.String(), nullable=False, server_default="live"))
        op.add_column(table, sa.Column("batch_jobs", sa.JSON(), nullable=True))
        op.add_column(
            table, sa.Column("batch_submitted_at", sa.DateTime(timezone=True), nullable=True)
        )
        op.add_column(
            table, sa.Column("batch_checked_at", sa.DateTime(timezone=True), nullable=True)
        )
    op.add_column("screening_runs", sa.Column("batch_error", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("screening_runs", "batch_error")
    for table in ("benchmark_runs", "screening_runs"):
        for col in ("batch_checked_at", "batch_submitted_at", "batch_jobs", "mode"):
            op.drop_column(table, col)

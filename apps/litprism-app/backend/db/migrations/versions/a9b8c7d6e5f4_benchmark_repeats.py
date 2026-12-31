"""benchmark runs can repeat the dataset several times

Additive only: a defaulted column and a nullable one.

Revision ID: a9b8c7d6e5f4
Revises: e6f7a8b9c1d2
Create Date: 2026-12-31 17:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a9b8c7d6e5f4"
down_revision: str | Sequence[str] | None = "e6f7a8b9c1d2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "benchmark_runs",
        sa.Column("repeats", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column("benchmark_runs", sa.Column("repeat_metrics", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("benchmark_runs", "repeat_metrics")
    op.drop_column("benchmark_runs", "repeats")

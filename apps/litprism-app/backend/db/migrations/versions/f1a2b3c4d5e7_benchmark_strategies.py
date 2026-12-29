"""benchmark strategies: strategy, model, cost and timing on benchmark runs

Additive only: a defaulted strategy and counters, the rest nullable.

Revision ID: f1a2b3c4d5e7
Revises: e1f2a3b4c5d6
Create Date: 2026-12-30 00:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f1a2b3c4d5e7"
down_revision: str | Sequence[str] | None = "e1f2a3b4c5d6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "benchmark_runs",
        sa.Column("strategy", sa.String(), nullable=False, server_default="baseline"),
    )
    op.add_column("benchmark_runs", sa.Column("model", sa.String(), nullable=True))
    op.add_column(
        "benchmark_runs", sa.Column("calls", sa.Integer(), nullable=False, server_default="0")
    )
    op.add_column("benchmark_runs", sa.Column("input_tokens", sa.Integer(), nullable=True))
    op.add_column("benchmark_runs", sa.Column("output_tokens", sa.Integer(), nullable=True))
    op.add_column("benchmark_runs", sa.Column("duration_seconds", sa.Float(), nullable=True))
    op.add_column(
        "benchmark_runs",
        sa.Column("excluded_from_scoring", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    for col in (
        "excluded_from_scoring",
        "duration_seconds",
        "output_tokens",
        "input_tokens",
        "calls",
        "model",
        "strategy",
    ):
        op.drop_column("benchmark_runs", col)

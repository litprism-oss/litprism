"""benchmark escalation: stronger model and number of records sent to it

Additive only: two nullable columns.

Revision ID: a2b3c4d5e6f8
Revises: f1a2b3c4d5e7
Create Date: 2026-12-30 12:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a2b3c4d5e6f8"
down_revision: str | Sequence[str] | None = "f1a2b3c4d5e7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("benchmark_runs", sa.Column("escalation_model", sa.String(), nullable=True))
    op.add_column("benchmark_runs", sa.Column("escalated", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("benchmark_runs", "escalated")
    op.drop_column("benchmark_runs", "escalation_model")

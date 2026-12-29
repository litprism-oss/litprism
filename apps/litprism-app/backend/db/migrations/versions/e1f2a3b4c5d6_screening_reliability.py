"""screening reliability: automatic second pass flag, sampling settings on results

Additive only: a defaulted flag on runs and two nullable columns on results.

Revision ID: e1f2a3b4c5d6
Revises: d1e2f3a4b5c6
Create Date: 2026-12-29 23:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e1f2a3b4c5d6"
down_revision: str | Sequence[str] | None = "d1e2f3a4b5c6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "screening_runs",
        sa.Column("auto_retry_done", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("screening_results", sa.Column("temperature", sa.Float(), nullable=True))
    op.add_column("screening_results", sa.Column("seed", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("screening_results", "seed")
    op.drop_column("screening_results", "temperature")
    op.drop_column("screening_runs", "auto_retry_done")

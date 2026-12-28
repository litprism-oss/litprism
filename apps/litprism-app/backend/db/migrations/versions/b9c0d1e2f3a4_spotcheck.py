"""spot-check of model exclusions

Additive only: nullable run settings and a defaulted flag on results.

Revision ID: b9c0d1e2f3a4
Revises: a7b8c9d0e1f2
Create Date: 2026-12-27 14:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b9c0d1e2f3a4"
down_revision: str | Sequence[str] | None = "a7b8c9d0e1f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("screening_runs", sa.Column("spotcheck_rate", sa.Float(), nullable=True))
    op.add_column("screening_runs", sa.Column("spotcheck_min", sa.Integer(), nullable=True))
    op.add_column(
        "screening_results",
        sa.Column("spotcheck", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column("screening_results", sa.Column("spotcheck_verdict", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("screening_results", "spotcheck_verdict")
    op.drop_column("screening_results", "spotcheck")
    op.drop_column("screening_runs", "spotcheck_min")
    op.drop_column("screening_runs", "spotcheck_rate")

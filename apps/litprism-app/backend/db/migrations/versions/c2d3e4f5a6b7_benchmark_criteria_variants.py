"""benchmark runs can screen with reworded criteria

Additive only: two nullable columns. Null = the dataset's published criteria.

Revision ID: c2d3e4f5a6b7
Revises: b1c2d3e4f5a6
Create Date: 2027-01-01 22:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c2d3e4f5a6b7"
down_revision: str | Sequence[str] | None = "b1c2d3e4f5a6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("benchmark_runs", sa.Column("criteria", sa.JSON(), nullable=True))
    op.add_column("benchmark_runs", sa.Column("criteria_label", sa.String(80), nullable=True))


def downgrade() -> None:
    op.drop_column("benchmark_runs", "criteria_label")
    op.drop_column("benchmark_runs", "criteria")

"""full-text exclusion reason on screening results

Additive only: one nullable column.

Revision ID: e5f6a7b8c9d0
Revises: d4e5f6a7b8c9
Create Date: 2026-12-27 12:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e5f6a7b8c9d0"
down_revision: str | Sequence[str] | None = "d4e5f6a7b8c9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("screening_results", sa.Column("exclusion_reason", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("screening_results", "exclusion_reason")

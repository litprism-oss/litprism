"""upload source details for PRISMA-S

Additive only: two nullable columns.

Revision ID: f6a7b8c9d0e1
Revises: e5f6a7b8c9d0
Create Date: 2026-12-27 13:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f6a7b8c9d0e1"
down_revision: str | Sequence[str] | None = "e5f6a7b8c9d0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("upload_records", sa.Column("platform", sa.String(), nullable=True))
    op.add_column("upload_records", sa.Column("date_searched", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("upload_records", "date_searched")
    op.drop_column("upload_records", "platform")

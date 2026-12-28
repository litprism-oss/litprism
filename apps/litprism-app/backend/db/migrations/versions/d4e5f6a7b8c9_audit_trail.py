"""audit trail: activity_events, prompt_version, overridden_by

Additive only: a new table and two nullable columns.

Revision ID: d4e5f6a7b8c9
Revises: b8d2e4f6a1c3
Create Date: 2026-12-27 10:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d4e5f6a7b8c9"
down_revision: str | Sequence[str] | None = "b8d2e4f6a1c3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "activity_events",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "project_id",
            sa.String(),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("detail", sa.JSON(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_activity_events_project_id", "activity_events", ["project_id"])
    op.create_index(
        "ix_activity_events_project_created", "activity_events", ["project_id", "created_at"]
    )
    with op.batch_alter_table("screening_results") as batch:
        batch.add_column(sa.Column("prompt_version", sa.String(), nullable=True))
        batch.add_column(sa.Column("overridden_by", sa.String(), nullable=True))
        batch.create_foreign_key(
            "fk_screening_results_overridden_by",
            "users",
            ["overridden_by"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("screening_results") as batch:
        batch.drop_constraint("fk_screening_results_overridden_by", type_="foreignkey")
        batch.drop_column("overridden_by")
        batch.drop_column("prompt_version")
    op.drop_index("ix_activity_events_project_created", table_name="activity_events")
    op.drop_index("ix_activity_events_project_id", table_name="activity_events")
    op.drop_table("activity_events")

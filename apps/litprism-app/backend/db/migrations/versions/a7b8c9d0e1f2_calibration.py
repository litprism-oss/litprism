"""calibration rounds and items

Additive only: two new tables.

Revision ID: a7b8c9d0e1f2
Revises: f6a7b8c9d0e1
Create Date: 2026-12-27 14:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7b8c9d0e1f2"
down_revision: str | Sequence[str] | None = "f6a7b8c9d0e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "calibration_rounds",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "project_id",
            sa.String(),
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("criteria_id", sa.String(), sa.ForeignKey("criteria.id"), nullable=False),
        sa.Column(
            "created_by", sa.String(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("sample_size", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
    )
    op.create_index("ix_calibration_rounds_project_id", "calibration_rounds", ["project_id"])
    op.create_table(
        "calibration_items",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "round_id",
            sa.String(),
            sa.ForeignKey("calibration_rounds.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "article_id",
            sa.String(),
            sa.ForeignKey("articles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("user_decision", sa.String(), nullable=True),
        sa.Column("model_decision", sa.String(), nullable=False),
        sa.Column("model_confidence", sa.Float(), nullable=False),
        sa.Column("model_reasoning", sa.Text(), nullable=False),
        sa.Column("criteria_hits", sa.JSON(), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_calibration_items_round_id", "calibration_items", ["round_id"])


def downgrade() -> None:
    op.drop_index("ix_calibration_items_round_id", table_name="calibration_items")
    op.drop_table("calibration_items")
    op.drop_index("ix_calibration_rounds_project_id", table_name="calibration_rounds")
    op.drop_table("calibration_rounds")

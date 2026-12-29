"""one screening result per article, criteria version and stage

Removes duplicates left by overlapping runs, recomputes the run counters, then adds a unique
index. Works on PostgreSQL and SQLite.

Revision ID: d1e2f3a4b5c6
Revises: c0d1e2f3a4b5
Create Date: 2026-12-29 11:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d1e2f3a4b5c6"
down_revision: str | Sequence[str] | None = "c0d1e2f3a4b5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

INDEX = "uq_screening_results_article_criteria_stage"


def upgrade() -> None:
    conn = op.get_bind()
    rows = conn.execute(
        sa.text(
            "SELECT id, article_id, criteria_id, stage, decision, human_override, screened_at "
            "FROM screening_results"
        )
    ).all()
    groups: dict[tuple, list] = {}
    for row in rows:
        groups.setdefault((row.article_id, row.criteria_id, row.stage), []).append(row)

    def newest(items):
        return max(items, key=lambda r: (r.screened_at, r.id))

    doomed: list[str] = []
    for items in groups.values():
        if len(items) < 2:
            continue
        overrides = [r for r in items if r.human_override]
        real = [r for r in items if r.decision != "error"]
        keep = newest(overrides or real or items)
        doomed.extend(r.id for r in items if r.id != keep.id)

    for i in range(0, len(doomed), 500):
        batch = doomed[i : i + 500]
        conn.execute(
            sa.text("DELETE FROM screening_results WHERE id IN :ids").bindparams(
                sa.bindparam("ids", expanding=True)
            ),
            {"ids": batch},
        )

    conn.execute(
        sa.text(
            "UPDATE screening_runs SET "
            "screened_count = (SELECT COUNT(*) FROM screening_results r "
            "WHERE r.screening_run_id = screening_runs.id), "
            "error_count = (SELECT COUNT(*) FROM screening_results r "
            "WHERE r.screening_run_id = screening_runs.id AND r.decision = 'error')"
        )
    )
    op.create_index(INDEX, "screening_results", ["article_id", "criteria_id", "stage"], unique=True)


def downgrade() -> None:
    op.drop_index(INDEX, table_name="screening_results")

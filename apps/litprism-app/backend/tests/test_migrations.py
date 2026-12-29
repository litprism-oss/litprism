"""Alembic history stays one straight line with unique revision ids.

Unit tests build the schema from the models, so a broken migration chain would otherwise
first show up in the deploy's `alembic upgrade head`.
"""

import ast
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory

BACKEND = Path(__file__).resolve().parents[1]
VERSIONS = BACKEND / "db" / "migrations" / "versions"


def _script_directory() -> ScriptDirectory:
    return ScriptDirectory.from_config(Config(str(BACKEND / "alembic.ini")))


def _revision_ids() -> list[str]:
    ids = []
    for path in sorted(VERSIONS.glob("*.py")):
        for node in ast.parse(path.read_text()).body:
            target = getattr(node, "target", None) or (getattr(node, "targets", None) or [None])[0]
            if isinstance(target, ast.Name) and target.id == "revision":
                ids.append(ast.literal_eval(node.value))
    return ids


def test_revision_ids_are_unique():
    ids = _revision_ids()
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    assert not duplicates, f"migration revision ids used more than once: {duplicates}"


def test_single_head():
    heads = _script_directory().get_heads()
    assert len(heads) == 1, f"expected one Alembic head, found {heads}"


def test_unique_screening_results_migration_keeps_one_row_per_article(tmp_path):
    """Duplicates from overlapping runs: an override wins, then the newest real result, then
    the newest row; run counters are recomputed and the unique index is added."""
    import importlib.util
    from datetime import UTC, datetime, timedelta

    import sqlalchemy as sa
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from db.models import Base

    engine = sa.create_engine(f"sqlite:///{tmp_path / 'm.db'}")
    Base.metadata.create_all(engine)
    index = "uq_screening_results_article_criteria_stage"
    with engine.begin() as conn:
        conn.execute(sa.text(f"DROP INDEX {index}"))
        now = datetime(2026, 12, 29, tzinfo=UTC)
        t = Base.metadata.tables
        conn.execute(sa.insert(t["users"]).values(id="u", email="u@x.org"))
        conn.execute(
            sa.insert(t["projects"]).values(
                id="p", name="P", review_type="systematic", owner_id="u", created_at=now
            )
        )
        conn.execute(
            sa.insert(t["criteria"]).values(
                id="c", project_id="p", version=1, inclusion=[], exclusion=[], created_at=now
            )
        )
        for aid in ("a1", "a2", "a3"):
            conn.execute(
                sa.insert(t["articles"]).values(
                    id=aid, project_id="p", title="t", source="upload", authors=[], created_at=now
                )
            )
        for rid in ("r1", "r2"):
            conn.execute(
                sa.insert(t["screening_runs"]).values(
                    id=rid,
                    project_id="p",
                    criteria_id="c",
                    stage="abstract",
                    status="completed",
                    total_articles=3,
                    screened_count=99,
                    error_count=99,
                    chunk_size=50,
                    created_at=now,
                )
            )

        def add(rid, aid, run, decision, minutes, override=False):
            conn.execute(
                sa.text(
                    "INSERT INTO screening_results (id, article_id, project_id, criteria_id, "
                    "screening_run_id, stage, decision, confidence, reasoning, criteria_hits, "
                    "model_used, llm_provider, human_override, spotcheck, screened_at) "
                    "VALUES (:id, :a, 'p', 'c', :run, 'abstract', :d, 0.5, 'r', '[]', 'm', 'p', "
                    ":o, 0, :t)"
                ),
                {
                    "id": rid,
                    "a": aid,
                    "run": run,
                    "d": decision,
                    "o": override,
                    "t": now + timedelta(minutes=minutes),
                },
            )

        add("a1-old-override", "a1", "r1", "exclude", 1, override=True)
        add("a1-new", "a1", "r2", "include", 5)
        add("a2-real", "a2", "r1", "include", 1)
        add("a2-newer-error", "a2", "r2", "error", 5)
        add("a3-old-error", "a3", "r1", "error", 1)
        add("a3-new-error", "a3", "r2", "error", 5)

    path = VERSIONS / "d1e2f3a4b5c6_unique_screening_results.py"
    spec = importlib.util.spec_from_file_location("unique_results_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with engine.begin() as conn, Operations.context(MigrationContext.configure(conn)):
        module.upgrade()

    with engine.connect() as conn:
        kept = {r.id for r in conn.execute(sa.text("SELECT id FROM screening_results"))}
        runs = {
            r.id: (r.screened_count, r.error_count)
            for r in conn.execute(
                sa.text("SELECT id, screened_count, error_count FROM screening_runs")
            )
        }
        indexes = {i["name"]: i for i in sa.inspect(conn).get_indexes("screening_results")}
    assert kept == {"a1-old-override", "a2-real", "a3-new-error"}
    assert runs == {"r1": (2, 0), "r2": (1, 1)}
    assert indexes[index]["unique"]

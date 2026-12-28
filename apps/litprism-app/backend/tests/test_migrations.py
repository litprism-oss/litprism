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

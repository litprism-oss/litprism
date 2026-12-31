"""Built-in benchmark datasets: seeding into the database and scoring a run."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from db.models import BenchmarkDataset, BenchmarkRecord
from litprism.screen.benchmark import compute_metrics
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

DATA_DIR = Path(__file__).parent / "benchmark_data"
CHUNK = 10  # records screened between progress updates


async def seed_datasets(db: AsyncSession) -> int:
    """Insert any bundled dataset that is not in the database yet. Safe to call on every start."""
    bundled = {
        p: json.loads(p.read_text(encoding="utf-8")) for p in sorted(DATA_DIR.glob("*.json"))
    }
    wanted = {d["slug"] for d in bundled.values()}
    current = {d.slug: d for d in (await db.execute(select(BenchmarkDataset))).scalars()}
    existing = set(current)
    # Keep wording and criteria of existing datasets in step with the bundled files.
    for data in bundled.values():
        ds = current.get(data["slug"])
        if ds is not None:
            ds.name, ds.description = data["name"], data["description"]
            ds.source, ds.criteria = data.get("source"), data["criteria"]
    # Drop datasets that are no longer bundled (records and runs go with them, by cascade).
    for ds in (
        await db.execute(select(BenchmarkDataset).where(BenchmarkDataset.slug.not_in(wanted)))
    ).scalars():
        await db.delete(ds)
    added = 0
    for data in bundled.values():
        if data["slug"] in existing:
            continue
        records = data["records"]
        ds = BenchmarkDataset(
            slug=data["slug"],
            name=data["name"],
            description=data["description"],
            source=data.get("source"),
            criteria=data["criteria"],
            record_count=len(records),
            relevant_count=sum(1 for r in records if r["label"]),
        )
        db.add(ds)
        await db.flush()
        db.add_all(
            BenchmarkRecord(
                dataset_id=ds.id,
                title=r["title"],
                abstract=r["abstract"] or None,
                label=bool(r["label"]),
            )
            for r in records
        )
        added += 1
    await db.commit()
    return added


def score(
    results: list, labels: dict[str, bool], errors: int, titles: dict[str, str] | None = None
) -> dict:
    """Metrics as a JSON-friendly dict (see litprism.screen.benchmark.compute_metrics),
    plus what the AI kept, how many it was unsure about, and the relevant records it missed."""
    m = compute_metrics(results, labels, errors=errors)
    titles = titles or {}
    missed = [r for r in results if labels[r.article_id] and r.decision == "exclude"]
    return {
        "n": m.n,
        "relevant": m.relevant,
        "errors": m.errors,
        "recall": m.recall,
        "precision": m.precision,
        "specificity": m.specificity,
        "work_saved": m.work_saved,
        "missed": m.missed,
        "kept": sum(1 for r in results if r.decision != "exclude"),
        "uncertain": sum(1 for r in results if r.decision == "uncertain"),
        "missed_records": [
            {"title": titles.get(r.article_id, ""), "reasoning": (r.reasoning or "")[:400]}
            for r in missed[:10]
        ],
    }


_RANGE_KEYS = ("recall", "precision", "work_saved")


def missed_ids(results: list, labels: dict[str, bool]) -> list[str]:
    """Ids of relevant records the screen excluded."""
    return [r.article_id for r in results if labels[r.article_id] and r.decision == "exclude"]


def aggregate(
    passes: list[dict], pass_missed: list[list[str]], titles: dict[str, str] | None = None
) -> dict:
    """The mean of the passes' metrics, plus min and max of recall, precision and work saved,
    and the records missed in some passes but not all (where the model is unstable)."""
    titles = titles or {}
    first = passes[0]
    out = dict(first)
    for key, value in first.items():
        values = [p.get(key) for p in passes]
        if isinstance(value, bool) or not isinstance(value, int | float):
            continue
        nums = [v for v in values if isinstance(v, int | float)]
        if len(nums) == len(passes) and len(set(nums)) > 1:
            mean = sum(nums) / len(nums)
            out[key] = round(mean, 4) if isinstance(value, float) else round(mean, 1)
    for key in _RANGE_KEYS:
        nums = [p[key] for p in passes if isinstance(p.get(key), int | float)]
        out[f"{key}_min"] = min(nums) if nums else None
        out[f"{key}_max"] = max(nums) if nums else None
    counts: dict[str, int] = {}
    for ids in pass_missed:
        for rid in set(ids):
            counts[rid] = counts.get(rid, 0) + 1
    n = len(passes)
    out["passes"] = n
    out["unstable_records"] = sorted(
        (
            {"title": titles.get(rid, ""), "missed_in": c, "passes": n}
            for rid, c in counts.items()
            if c < n
        ),
        key=lambda d: (-d["missed_in"], d["title"]),
    )
    return out


def as_article(rec: BenchmarkRecord) -> SimpleNamespace:
    return SimpleNamespace(id=rec.id, title=rec.title, abstract=rec.abstract)

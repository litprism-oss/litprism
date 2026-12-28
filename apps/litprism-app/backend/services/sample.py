"""One-click sample review: a project pre-filled with a bundled, labelled dataset.

The dataset files in `benchmark_data/` are the single copy of the records, criteria and the
authors' labels. The labels are never stored on articles or results.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, date, datetime

from db.models import Criteria, Project
from enums import ReviewType
from sqlalchemy.ext.asyncio import AsyncSession

from services import activity
from services.benchmarks import DATA_DIR
from services.parsers import ParsedArticle
from services.upload_import import write_upload

SOURCE_LABEL = "Sample dataset"
PLATFORM = "LitPrism sample"


def load(slug: str) -> dict | None:
    """The bundled dataset with this slug, or None."""
    for path in sorted(DATA_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data["slug"] == slug:
            return data
    return None


def _pub_date(year: str | None) -> date | None:
    try:
        return date(int(str(year)), 1, 1)
    except (TypeError, ValueError):
        return None


async def create_sample_project(
    db: AsyncSession, dataset: dict, owner_id: str, *, threshold: float = 0.90
) -> Project:
    """Create the project, criteria v1, one upload with every record, and activity events.
    Adds everything to the session in one transaction; the caller commits."""
    project = Project(
        name=f"Sample: {dataset['name']}",
        research_question=dataset["description"],
        review_type=ReviewType.SYSTEMATIC,
        owner_id=owner_id,
        sample_slug=dataset["slug"],
    )
    db.add(project)
    await db.flush()
    await activity.record(
        db,
        project.id,
        activity.PROJECT_CREATED,
        f"Created the review \u201c{project.name}\u201d.",
        user_id=owner_id,
    )

    crit = dataset["criteria"]
    db.add(
        Criteria(
            project_id=project.id,
            version=1,
            inclusion=list(crit["inclusion"]),
            exclusion=list(crit["exclusion"]),
            uncertain_threshold=threshold,
            created_at=datetime.now(UTC),
            superseded_at=None,
        )
    )
    await activity.record(
        db,
        project.id,
        activity.CRITERIA_SAVED,
        "Saved criteria version 1.",
        user_id=owner_id,
        detail={"version": 1},
    )

    records = [
        ParsedArticle(
            title=r["title"],
            abstract=r.get("abstract") or None,
            doi=r.get("doi") or None,
            pub_date=_pub_date(r.get("year")),
            source="upload",
            upload_format="sample",
        )
        for r in dataset["records"]
    ]
    upload_id = str(uuid.uuid4())
    ids = await write_upload(
        db,
        project.id,
        upload_id=upload_id,
        filename=f"{dataset['slug']}-sample",
        fmt="sample",
        record_count=len(records),
        new_articles=records,
        source_label=SOURCE_LABEL,
        platform=PLATFORM,
    )
    await activity.record(
        db,
        project.id,
        activity.UPLOAD_IMPORTED,
        f"Added {len(ids)} records from the sample dataset.",
        user_id=owner_id,
        detail={
            "upload_id": upload_id,
            "filename": f"{dataset['slug']}-sample",
            "records": len(records),
            "new": len(ids),
            "source_label": SOURCE_LABEL,
            "platform": PLATFORM,
            "date_searched": None,
        },
    )
    return project

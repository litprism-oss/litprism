"""One-click sample review: creation, idempotence, per-user isolation, label check."""

import uuid
from datetime import UTC, datetime

from db.models import (
    ActivityEvent,
    Article,
    Criteria,
    Project,
    ScreeningResult,
    ScreeningRun,
    UploadRecord,
)
from services import sample
from sqlalchemy import func, select


async def _count(db, model, project_id):
    return (
        await db.execute(
            select(func.count()).select_from(model).where(model.project_id == project_id)
        )
    ).scalar_one()


async def test_create_sample_review(client, db):
    resp = await client.post("/projects/sample", json={})
    assert resp.status_code == 201, resp.text
    body = resp.json()
    data = sample.load("wilson-disease")
    assert body["name"] == "Sample: Wilson disease therapies"
    assert body["sample_slug"] == "wilson-disease"
    assert body["article_count"] == 150
    assert body["has_criteria"] is True
    assert body["screened_count"] == 0  # never starts screening

    pid = body["id"]
    assert await _count(db, Article, pid) == 150
    uploads = (await db.execute(select(UploadRecord).where(UploadRecord.project_id == pid))).all()
    assert len(uploads) == 1
    up = uploads[0][0]
    assert (up.source_label, up.platform, up.date_searched) == (
        "Sample dataset",
        "LitPrism sample",
        None,
    )
    crit = (await db.execute(select(Criteria).where(Criteria.project_id == pid))).scalar_one()
    assert crit.version == 1 and crit.superseded_at is None
    assert crit.inclusion == data["criteria"]["inclusion"]
    assert crit.exclusion == data["criteria"]["exclusion"]
    assert await _count(db, ScreeningRun, pid) == 0
    kinds = {
        e.kind
        for e in (
            await db.execute(select(ActivityEvent).where(ActivityEvent.project_id == pid))
        ).scalars()
    }
    assert {"project.created", "criteria.saved", "upload.imported"} <= kinds


async def test_second_call_returns_same_project_and_fresh_makes_new(client, db):
    first = (await client.post("/projects/sample", json={})).json()
    again = await client.post("/projects/sample", json={})
    assert again.status_code == 200
    assert again.json()["id"] == first["id"]
    fresh = await client.post("/projects/sample", json={"fresh": True})
    assert fresh.status_code == 201
    assert fresh.json()["id"] != first["id"]
    n = (
        await db.execute(
            select(func.count()).select_from(Project).where(Project.sample_slug.is_not(None))
        )
    ).scalar_one()
    assert n == 2


async def test_each_user_gets_their_own_sample(client, other_client):
    mine = (await client.post("/projects/sample", json={})).json()
    theirs = await other_client.post("/projects/sample", json={})
    assert theirs.status_code == 201
    assert theirs.json()["id"] != mine["id"]


async def test_unknown_slug_404(client):
    resp = await client.post("/projects/sample", json={"slug": "nope"})
    assert resp.status_code == 404


async def _fake_screening(db, project_id, include_titles):
    crit = (
        await db.execute(select(Criteria).where(Criteria.project_id == project_id))
    ).scalar_one()
    run = ScreeningRun(
        id=str(uuid.uuid4()),
        project_id=project_id,
        criteria_id=crit.id,
        stage="abstract",
        status="completed",
        total_articles=150,
        created_at=datetime.now(UTC),
    )
    db.add(run)
    arts = (await db.execute(select(Article).where(Article.project_id == project_id))).scalars()
    for a in arts:
        db.add(
            ScreeningResult(
                id=str(uuid.uuid4()),
                article_id=a.id,
                project_id=project_id,
                criteria_id=crit.id,
                screening_run_id=run.id,
                stage="abstract",
                decision="include" if a.title in include_titles else "exclude",
                confidence=0.9,
                reasoning="r",
                criteria_hits=[],
                model_used="m",
                llm_provider="p",
                screened_at=datetime.now(UTC),
            )
        )
    await db.commit()


async def test_sample_label_check_compares_with_authors(client, db):
    pid = (await client.post("/projects/sample", json={})).json()["id"]
    url = f"/projects/{pid}/screening/label-check/sample"
    assert (await client.post(url)).status_code == 409  # nothing screened yet

    records = sample.load("wilson-disease")["records"]
    relevant = [r["title"] for r in records if r["label"]]
    assert len(relevant) == 29
    await _fake_screening(db, pid, set(relevant[:20]))  # AI finds 20 of 29, nothing else
    resp = await client.post(url)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["uploaded"] == 150 and body["unmatched"] == 0
    assert body["matched"] == 150
    assert body["relevant"] == 29 and body["missed"] == 9
    assert abs(body["recall"] - 20 / 29) < 1e-9


async def test_sample_label_check_404_on_normal_project(client, project_id):
    resp = await client.post(f"/projects/{project_id}/screening/label-check/sample")
    assert resp.status_code == 404

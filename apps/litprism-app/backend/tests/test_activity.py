"""Audit trail: activity events, override attribution, pagination, audit-log CSV."""

import csv
import io
import uuid
from datetime import UTC, datetime, timedelta

from db.models import ActivityEvent, Article, ScreeningResult
from sqlalchemy import select


async def _events(db, project_id, kind=None):
    q = select(ActivityEvent).where(ActivityEvent.project_id == project_id)
    if kind:
        q = q.where(ActivityEvent.kind == kind)
    return list((await db.scalars(q.order_by(ActivityEvent.created_at))).all())


async def _article_with_result(db, project_id, criteria_id, **kw):
    article = Article(
        id=str(uuid.uuid4()),
        project_id=project_id,
        title="Sotagliflozin in heart failure",
        source="pubmed",
    )
    db.add(article)
    await db.flush()
    sr = ScreeningResult(
        id=str(uuid.uuid4()),
        article_id=article.id,
        project_id=project_id,
        criteria_id=criteria_id,
        stage="abstract",
        decision="exclude",
        confidence=0.9,
        reasoning="r",
        criteria_hits=[],
        model_used="gpt-test",
        llm_provider="openai",
        screened_at=datetime.now(UTC),
        prompt_version="1",
        **kw,
    )
    db.add(sr)
    await db.commit()
    return article, sr


async def test_project_created_writes_one_event(client, db, project_id):
    events = await _events(db, project_id, "project.created")
    assert len(events) == 1
    assert events[0].user_id == "test-user"


async def test_saving_criteria_writes_one_event_with_diff(client, db, project_id):
    await client.post(
        f"/projects/{project_id}/criteria", json={"inclusion": ["RCT"], "exclusion": ["Animal"]}
    )
    await client.post(
        f"/projects/{project_id}/criteria",
        json={"inclusion": ["RCT", "Adults"], "exclusion": ["Pig", "Review"]},
    )
    events = await _events(db, project_id, "criteria.saved")
    assert len(events) == 2
    assert events[0].summary == "Saved criteria version 1."
    assert events[1].summary == "Saved criteria version 2 (I2 added, E1 changed, E2 added)."


async def test_override_records_user_and_one_event(client, db, project_id, criteria_id):
    article, sr = await _article_with_result(db, project_id, criteria_id)
    resp = await client.post(
        f"/projects/{project_id}/screening/{article.id}/override",
        json={"decision": "include", "note": "Population matches"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["prompt_version"] == "1"
    assert body["criteria_version"] == 1

    await db.refresh(sr)
    assert sr.overridden_by == "test-user"
    events = await _events(db, project_id, "decision.overridden")
    assert len(events) == 1
    assert "Exclude to Include" in events[0].summary
    assert events[0].detail["note"] == "Population matches"


async def test_screening_run_start_and_pause_write_events(client, db, project_id, mock_coordinator):
    await client.post(
        f"/projects/{project_id}/criteria", json={"inclusion": ["RCT"], "exclusion": []}
    )
    run = (
        await client.post(f"/projects/{project_id}/screening/run", json={"stage": "abstract"})
    ).json()
    assert len(await _events(db, project_id, "screening.started")) == 1
    r = await client.post(f"/projects/{project_id}/screening/runs/{run['id']}/cancel")
    assert r.status_code == 200
    assert len(await _events(db, project_id, "screening.paused")) == 1
    await client.post(f"/projects/{project_id}/screening/runs/{run['id']}/resume")
    assert len(await _events(db, project_id, "screening.resumed")) == 1


async def test_activity_lists_newest_first_with_initials_and_filters(client, db, project_id):
    await client.post(
        f"/projects/{project_id}/criteria", json={"inclusion": ["RCT"], "exclusion": []}
    )
    data = (await client.get(f"/projects/{project_id}/activity")).json()
    kinds = [e["kind"] for e in data["items"]]
    assert kinds == ["criteria.saved", "project.created"]
    assert data["items"][0]["user_initials"] == "ME"
    assert data["next_before"] is None

    only = (await client.get(f"/projects/{project_id}/activity?kind=criteria")).json()
    assert [e["kind"] for e in only["items"]] == ["criteria.saved"]


async def test_activity_pagination_by_cursor(client, db, project_id):
    base = datetime(2026, 1, 1, tzinfo=UTC)
    for i in range(5):
        db.add(
            ActivityEvent(
                id=f"e{i}",
                project_id=project_id,
                kind="export.downloaded",
                summary=f"event {i}",
                created_at=base + timedelta(minutes=i),
            )
        )
    await db.commit()
    first = (
        await client.get(
            f"/projects/{project_id}/activity", params={"kind": "export.downloaded", "limit": 2}
        )
    ).json()
    assert [e["summary"] for e in first["items"]] == ["event 4", "event 3"]
    assert first["next_before"]
    second = (
        await client.get(
            f"/projects/{project_id}/activity",
            params={"kind": "export.downloaded", "limit": 2, "before": first["next_before"]},
        )
    ).json()
    assert [e["summary"] for e in second["items"]] == ["event 2", "event 1"]
    third = (
        await client.get(
            f"/projects/{project_id}/activity",
            params={"kind": "export.downloaded", "limit": 2, "before": second["next_before"]},
        )
    ).json()
    assert [e["summary"] for e in third["items"]] == ["event 0"]
    assert third["next_before"] is None


async def test_activity_stranger_gets_404(other_client, project_id):
    resp = await other_client.get(f"/projects/{project_id}/activity")
    assert resp.status_code == 404


async def test_audit_log_csv_columns_and_rows(client, db, project_id, criteria_id):
    article, _ = await _article_with_result(db, project_id, criteria_id)
    await client.post(
        f"/projects/{project_id}/screening/{article.id}/override",
        json={"decision": "include", "note": "=HYPERLINK(1)"},
    )
    resp = await client.get(f"/projects/{project_id}/export/audit-log")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(resp.text)))
    assert list(rows[0].keys()) == [
        "article_id", "title", "stage", "decision", "confidence", "model", "prompt_version",
        "criteria_version", "human_decision", "overridden_by", "human_note", "screened_at",
        "overridden_at",
    ]  # fmt: skip
    assert len(rows) == 1
    row = rows[0]
    assert row["prompt_version"] == "1"
    assert row["criteria_version"] == "1"
    assert row["human_decision"] == "include"
    assert row["overridden_by"] == "member@example.com"
    assert row["human_note"] == "'=HYPERLINK(1)"
    assert len(await _events(db, project_id, "export.downloaded")) == 1


async def test_export_and_fulltext_write_events(client, db, project_id):
    assert (await client.get(f"/projects/{project_id}/export/csv")).status_code == 200
    events = await _events(db, project_id, "export.downloaded")
    assert len(events) == 1
    assert "CSV" in events[0].summary

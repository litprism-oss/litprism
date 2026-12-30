"""Notifications when long tasks finish: creation, once-only, email rules, API, ownership."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from config import settings
from db.models import Notification, Project, ScreeningRun, User
from services import notifications as svc
from sqlalchemy import func, select
from tasks.screening import _maybe_complete_run


@pytest.fixture
def email_on(monkeypatch):
    monkeypatch.setattr(settings, "resend_api_key", "re_test")
    monkeypatch.setattr(settings, "email_from", "LitPrism <notify@example.com>")


async def _owner(db, project_id) -> User:
    project = await db.get(Project, project_id)
    return await db.get(User, project.owner_id)


async def _run(db, project_id, criteria_id, *, errors=0, minutes=1) -> ScreeningRun:
    now = datetime.now(UTC)
    run = ScreeningRun(
        id=str(uuid.uuid4()),
        project_id=project_id,
        criteria_id=criteria_id,
        stage="abstract",
        status="running",
        total_articles=0,
        screened_count=0,
        error_count=errors,
        created_at=now.replace(minute=0, second=0),
        started_at=now.replace(minute=0, second=0),
    )
    db.add(run)
    await db.commit()
    return run


async def _count(db, user_id=None) -> int:
    stmt = select(func.count()).select_from(Notification)
    if user_id:
        stmt = stmt.where(Notification.user_id == user_id)
    return await db.scalar(stmt)


async def test_run_completion_notifies_the_owner_once(db, project_id, criteria_id):
    owner = await _owner(db, project_id)
    run = await _run(db, project_id, criteria_id)
    await _maybe_complete_run(run.id, project_id, criteria_id, "abstract", db)
    # The coordinator can run twice; the second pass must not add another notice.
    run2 = await db.get(ScreeningRun, run.id)
    run2.status = "running"
    await db.commit()
    await _maybe_complete_run(run.id, project_id, criteria_id, "abstract", db)

    rows = (await db.execute(select(Notification))).scalars().all()
    assert len(rows) == 1
    n = rows[0]
    assert n.user_id == owner.id and n.kind == "screening_done"
    assert n.title == "Abstract screening finished: Test Project"
    assert n.link == f"/projects/{project_id}/screening"
    assert "included" in n.body and "Took" in n.body


async def test_run_with_errors_left_is_a_stopped_notice(db, project_id, criteria_id):
    run = await _run(db, project_id, criteria_id, errors=12)
    await _maybe_complete_run(run.id, project_id, criteria_id, "abstract", db)
    n = (await db.execute(select(Notification))).scalar_one()
    assert n.kind == "screening_failed"
    assert n.title == "Screening stopped: 12 records need a retry"


async def test_recipients_are_deduplicated(db, project_id):
    owner = await _owner(db, project_id)
    ids = await svc.project_recipients(db, project_id, owner.id, "nobody", None)
    assert ids == [owner.id]
    created = await svc.notify(
        db,
        user_ids=[owner.id, owner.id],
        project_id=project_id,
        kind=svc.FULLTEXT_DONE,
        title="t",
        body="b",
        link="/",
        dedupe_id="x",
    )
    assert len(created) == 1 and await _count(db) == 1


async def test_email_threshold_long_skips_short_runs_and_sends_long_ones(db, project_id, email_on):
    owner = await _owner(db, project_id)
    owner.email_notifications = "long"
    await db.commit()
    with patch("tasks.notifications.send_email.delay") as delay:
        for seconds, key in ((120, "short"), (360, "long")):
            await svc.notify(
                db,
                user_ids=[owner.id],
                project_id=project_id,
                kind=svc.SCREENING_DONE,
                title=key,
                body="b",
                link="/",
                duration_seconds=seconds,
                dedupe_id=key,
            )
    assert delay.call_count == 1
    sent = await db.scalar(select(Notification.id).where(Notification.title == "long"))
    delay.assert_called_once_with(sent)


async def test_email_modes_all_off_and_batch(db, project_id, email_on):
    owner = await _owner(db, project_id)
    assert svc.wants_email(owner, kind=svc.SCREENING_DONE, duration_seconds=1) is False
    owner.email_notifications = "all"
    assert svc.wants_email(owner, kind=svc.SCREENING_DONE, duration_seconds=1) is True
    owner.email_notifications = "off"
    assert svc.wants_email(owner, kind=svc.BATCH_DONE, duration_seconds=1) is False
    owner.email_notifications = "long"
    assert svc.wants_email(owner, kind=svc.BATCH_DONE, duration_seconds=1) is True


async def test_no_email_when_not_configured(db, project_id, monkeypatch):
    monkeypatch.setattr(settings, "resend_api_key", "")
    owner = await _owner(db, project_id)
    owner.email_notifications = "all"
    await db.commit()
    with patch("tasks.notifications.send_email.delay") as delay:
        await svc.notify(
            db,
            user_ids=[owner.id],
            project_id=project_id,
            kind=svc.SCREENING_DONE,
            title="t",
            body="b",
            link="/",
            dedupe_id="x",
        )
    delay.assert_not_called()
    assert await _count(db) == 1  # still shown in the app


async def test_resend_payload_and_emailed_at(db, project_id, email_on):
    owner = await _owner(db, project_id)
    owner.notify_email = "me@example.org"
    await db.commit()
    (nid,) = await svc.notify(
        db,
        user_ids=[owner.id],
        project_id=project_id,
        kind=svc.SCREENING_DONE,
        title="Done <b>",
        body="3 included",
        link=f"/projects/{project_id}/screening",
        dedupe_id="x",
    )
    response = MagicMock()
    response.raise_for_status = MagicMock()
    post = AsyncMock(return_value=response)
    with patch("httpx.AsyncClient.post", post):
        assert await svc.deliver(db, nid) is True
        assert await svc.deliver(db, nid) is False  # sent once
    assert post.await_count == 1
    assert post.await_args.args[0] == "https://api.resend.com/emails"
    assert post.await_args.kwargs["headers"]["Authorization"] == "Bearer re_test"
    payload = post.await_args.kwargs["json"]
    assert payload["to"] == ["me@example.org"] and payload["from"].startswith("LitPrism")
    assert "Open in LitPrism" in payload["html"] and "&lt;b&gt;" in payload["html"]
    assert f"{settings.app_url}/projects/{project_id}/screening" in payload["text"]
    row = await db.get(Notification, nid)
    assert row.emailed_at is not None


async def test_list_read_and_ownership(client, other_client, db, project_id):
    owner = await _owner(db, project_id)
    ids = []
    for key in ("a", "b"):
        ids += await svc.notify(
            db,
            user_ids=[owner.id],
            project_id=project_id,
            kind=svc.FULLTEXT_DONE,
            title=key,
            body="b",
            link="/",
            dedupe_id=key,
        )
    listing = (await client.get("/notifications")).json()
    assert listing["unread_count"] == 2 and len(listing["items"]) == 2

    assert (await other_client.get("/notifications")).json() == {"items": [], "unread_count": 0}
    assert (await other_client.post(f"/notifications/{ids[0]}/read")).status_code == 404

    assert (await client.post(f"/notifications/{ids[0]}/read")).status_code == 200
    assert (await client.get("/notifications?unread=true")).json()["unread_count"] == 1
    assert len((await client.get("/notifications?unread=false")).json()["items"]) == 1
    assert (await client.post("/notifications/read-all")).status_code == 204
    assert (await client.get("/notifications")).json()["unread_count"] == 0


async def test_settings_routes(client, db, monkeypatch):
    monkeypatch.setattr(settings, "resend_api_key", "")
    got = (await client.get("/me/notification-settings")).json()
    assert got["email_notifications"] == "long" and got["email_configured"] is False

    put = await client.put(
        "/me/notification-settings",
        json={"notify_email": " me@example.org ", "email_notifications": "all"},
    )
    assert put.status_code == 200
    assert put.json()["notify_email"] == "me@example.org"
    assert put.json()["email_notifications"] == "all"
    bad = await client.put(
        "/me/notification-settings", json={"notify_email": "nope", "email_notifications": "all"}
    )
    assert bad.status_code == 422
    worse = await client.put(
        "/me/notification-settings", json={"notify_email": None, "email_notifications": "weekly"}
    )
    assert worse.status_code == 422


async def test_test_email(client, db, email_on, monkeypatch):
    await client.put(
        "/me/notification-settings",
        json={"notify_email": "me@example.org", "email_notifications": "long"},
    )
    send = AsyncMock()
    with patch("services.notifications.send_email_message", send):
        resp = await client.post("/me/notification-settings/test")
    assert resp.status_code == 200
    assert send.await_args.args[0] == "me@example.org"

    monkeypatch.setattr(settings, "resend_api_key", "")
    off = await client.post("/me/notification-settings/test")
    assert off.status_code == 409 and "isn't set up" in off.json()["detail"]


def test_took_reads_plainly():
    assert svc.took(None) == "under a minute"
    assert svc.took(250) == "4 min"
    assert svc.took(3900) == "1 h 5 min"


async def test_fulltext_and_benchmark_tasks_notify(db, project_id):
    from db.models import BenchmarkDataset, BenchmarkRun
    from tasks import benchmark as bench_task
    from tasks import fulltext as ft_task

    owner = await _owner(db, project_id)
    counts = {"retrieved": 3, "unavailable": 1, "errors": 0}
    await ft_task._notify_done(db, project_id, counts, 5, "t1")
    await ft_task._notify_done(db, project_id, counts, 5, "t1")
    await ft_task._notify_done(db, project_id, {}, 5, "t2")
    ft = (
        await db.execute(select(Notification).where(Notification.kind == "fulltext_done"))
    ).scalar_one()
    assert ft.title == "Full texts fetched: 3 of 4 found" and ft.link.endswith("/fulltext")

    ds = BenchmarkDataset(
        slug="s", name="Wilson", description="d", criteria={}, record_count=0, relevant_count=0
    )
    db.add(ds)
    await db.commit()
    run = BenchmarkRun(
        dataset_id=ds.id,
        owner_id=owner.id,
        status="completed",
        strategy="two-pass",
        metrics={"recall": 0.95},
        duration_seconds=90,
    )
    db.add(run)
    await db.commit()
    await bench_task._notify_done(db, run, ds)
    n = (
        await db.execute(select(Notification).where(Notification.kind == "benchmark_done"))
    ).scalar_one()
    assert n.title == "Benchmark finished: Wilson · two-pass" and n.link == "/benchmarks"
    assert "95%" in n.body

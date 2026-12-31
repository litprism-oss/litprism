"""Pause at the AI's daily limit: keep results, resume by itself, tell people once."""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

from config import settings
from db.models import (
    Article,
    BenchmarkDataset,
    BenchmarkRun,
    Notification,
    Project,
    ScreeningResult,
    ScreeningRun,
)
from litprism.screen.llm import DailyQuotaExceeded
from litprism.screen.models import ScreeningResult as ScreenResult
from services import quota
from services.benchmarks import seed_datasets
from sqlalchemy import func, select
from tasks import benchmark as benchmark_task
from tasks import quota as quota_task
from tasks.screening import _run_chunk

from tests.test_benchmarks import _Ctx


async def _run(db, project_id, criteria_id, **kw) -> ScreeningRun:
    now = datetime.now(UTC)
    fields = {
        "id": str(uuid.uuid4()),
        "project_id": project_id,
        "criteria_id": criteria_id,
        "stage": "abstract",
        "status": "running",
        "total_articles": 3,
        "screened_count": 0,
        "error_count": 0,
        "created_at": now,
        "started_at": now,
    }
    fields.update(kw)
    run = ScreeningRun(**fields)
    db.add(run)
    await db.commit()
    return run


async def _article(db, project_id, title="A") -> Article:
    a = Article(id=str(uuid.uuid4()), project_id=project_id, title=title, source="pubmed")
    db.add(a)
    await db.commit()
    return a


def _quota(hours: float = 5) -> DailyQuotaExceeded:
    return DailyQuotaExceeded(datetime.now(UTC) + timedelta(hours=hours), "gemini/m")


class _Screener:
    _config = MagicMock(provider="gemini", model="m")

    def __init__(self, fail_after: int | None = 0):
        self.fail_after = fail_after
        self.seen: list[str] = []

    async def ascreen_batch(self, articles, criteria, stage="abstract"):
        if self.fail_after is not None and len(self.seen) >= self.fail_after:
            raise _quota()
        results = []
        for a in articles:
            self.seen.append(a.id)
            results.append(
                ScreenResult(
                    article_id=a.id,
                    decision="include",
                    confidence=0.9,
                    reasoning="x",
                    criteria_hits=[],
                    model_used="m",
                    llm_provider="gemini",
                    stage=stage,
                    screened_at=datetime.now(UTC),
                )
            )
        return results, []


async def _chunk(db, run_id, ids, screener):
    with (
        patch("db.engine.AsyncSessionLocal", return_value=_Ctx(db)),
        patch("litprism.screen.screener.Screener.from_env", return_value=screener),
        patch("tasks.screening.screen_chunk"),
    ):
        await _run_chunk(run_id, ids)


async def _notices(db) -> int:
    return await db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(Notification.kind == "paused_daily_limit")
    )


async def test_chunk_pauses_the_run_when_the_daily_limit_is_reached(db, project_id, criteria_id):
    a = await _article(db, project_id)
    run = await _run(db, project_id, criteria_id)
    await _chunk(db, run.id, [a.id], _Screener(fail_after=0))
    await db.refresh(run)
    assert run.status == "paused" and run.paused_reason == "daily_limit"
    assert run.resume_at is not None
    assert await db.scalar(select(func.count()).select_from(ScreeningResult)) == 0
    assert await _notices(db) == 1


async def test_results_stored_before_the_limit_are_kept(db, project_id, criteria_id):
    a, b = await _article(db, project_id, "a"), await _article(db, project_id, "b")
    run = await _run(db, project_id, criteria_id)
    await _chunk(db, run.id, [a.id], _Screener(fail_after=None))
    await _chunk(db, run.id, [b.id], _Screener(fail_after=0))
    await db.refresh(run)
    assert run.status == "paused" and run.screened_count == 1
    assert await db.scalar(select(func.count()).select_from(ScreeningResult)) == 1


async def test_pausing_again_the_same_day_sends_no_second_notice(db, project_id, criteria_id):
    a = await _article(db, project_id)
    run = await _run(db, project_id, criteria_id)
    await _chunk(db, run.id, [a.id], _Screener(fail_after=0))
    run.status = "running"
    await db.commit()
    await _chunk(db, run.id, [a.id], _Screener(fail_after=0))
    await db.refresh(run)
    assert run.status == "paused"
    assert await _notices(db) == 1


async def test_beat_resumes_only_runs_whose_time_has_come(db, project_id, criteria_id):
    past = datetime.now(UTC) - timedelta(minutes=1)
    due = await _run(
        db, project_id, criteria_id, status="paused", paused_reason="daily_limit", resume_at=past
    )
    later = await _run(
        db,
        project_id,
        criteria_id,
        status="paused",
        paused_reason="daily_limit",
        resume_at=datetime.now(UTC) + timedelta(hours=3),
    )
    manual = await _run(db, project_id, criteria_id, status="paused")
    with (
        patch("db.engine.AsyncSessionLocal", return_value=_Ctx(db)),
        patch("tasks.screening.screen_coordinator") as coord,
    ):
        assert await quota_task.resume_due_runs() == 1
    coord.delay.assert_called_once_with(due.id)
    for r in (due, later, manual):
        await db.refresh(r)
    assert due.status == "running" and due.paused_reason is None and due.resume_at is None
    assert later.status == "paused" and manual.status == "paused"


async def test_try_now_resumes_a_paused_run(client, db, project_id, criteria_id):
    run = await _run(
        db,
        project_id,
        criteria_id,
        status="paused",
        paused_reason="daily_limit",
        resume_at=datetime.now(UTC) + timedelta(hours=3),
    )
    with patch("api.screening.screen_coordinator") as coord:
        resp = await client.post(f"/projects/{project_id}/screening/runs/{run.id}/resume")
    assert resp.status_code == 202
    assert resp.json()["paused_reason"] is None and resp.json()["resume_at"] is None
    coord.delay.assert_called_once_with(run.id)


async def test_a_paused_run_can_be_cancelled(client, db, project_id, criteria_id):
    run = await _run(
        db,
        project_id,
        criteria_id,
        status="paused",
        paused_reason="daily_limit",
        resume_at=datetime.now(UTC) + timedelta(hours=3),
    )
    resp = await client.post(f"/projects/{project_id}/screening/runs/{run.id}/cancel")
    assert resp.status_code == 200 and resp.json()["status"] == "cancelled"


async def test_paused_run_shows_in_running_now_with_its_message(
    client, db, project_id, criteria_id
):
    when = datetime.now(UTC) + timedelta(hours=3)
    await _run(
        db, project_id, criteria_id, status="paused", paused_reason="daily_limit", resume_at=when
    )
    [task] = (await client.get("/tasks/active")).json()["tasks"]
    assert task["status"] == "paused"
    assert task["detail"].startswith("Paused: the AI's daily free limit is reached")


async def test_watchdog_style_stale_expiry_skips_paused_benchmarks(client, db):
    await seed_datasets(db)
    ds = (await db.execute(select(BenchmarkDataset).limit(1))).scalar_one()
    run = BenchmarkRun(
        dataset_id=ds.id,
        status="paused",
        paused_reason="daily_limit",
        resume_at=datetime.now(UTC) + timedelta(hours=3),
        created_at=datetime.now(UTC) - timedelta(hours=3),
    )
    db.add(run)
    await db.commit()
    resp = await client.get(f"/benchmarks/runs/{run.id}")
    assert resp.json()["status"] == "paused"


async def _benchmark(db, **kw) -> BenchmarkRun:
    await seed_datasets(db)
    ds = (await db.execute(select(BenchmarkDataset).limit(1))).scalar_one()
    fields = {"status": "pending", "total": ds.record_count, **kw}
    run = BenchmarkRun(dataset_id=ds.id, **fields)
    db.add(run)
    await db.commit()
    return run


def _benchmark_screener(limit_after_chunks: int | None):
    state = {"chunks": 0}

    async def batch(articles, criteria, stage):
        if limit_after_chunks is not None and state["chunks"] >= limit_after_chunks:
            raise _quota()
        state["chunks"] += 1
        out = [
            ScreenResult(
                article_id=a.id,
                decision="include",
                confidence=0.9,
                reasoning="x",
                criteria_hits=[],
                model_used="fake",
                llm_provider="fake",
                stage="abstract",
                screened_at=datetime.now(UTC),
            )
            for a in articles
        ]
        return out, []

    screener = MagicMock()
    screener.calls = state["chunks"]
    screener.ascreen_batch = batch
    return screener


async def _run_benchmark(db, run, screener):
    with (
        patch("litprism.screen.screener.Screener.from_env", return_value=screener),
        patch("db.engine.AsyncSessionLocal", return_value=_Ctx(db)),
    ):
        await benchmark_task._run(run.id)
    await db.refresh(run)


async def test_benchmark_pauses_keeps_progress_and_finishes_after_resume(db):
    run = await _benchmark(db)
    await _run_benchmark(db, run, _benchmark_screener(limit_after_chunks=1))
    assert run.status == "paused" and run.paused_reason == "daily_limit"
    done = run.processed
    assert 0 < done < run.total and len(run.partial["results"]) == done

    run.status, run.paused_reason, run.resume_at = "pending", None, None
    await db.commit()
    await _run_benchmark(db, run, _benchmark_screener(limit_after_chunks=None))
    assert run.status == "completed", run.error
    assert run.metrics["n"] == run.total and run.partial is None


async def test_benchmark_task_stops_when_the_run_was_marked_failed(db):
    run = await _benchmark(db)
    screener = _benchmark_screener(limit_after_chunks=None)
    inner = screener.ascreen_batch

    async def expire_then_screen(articles, criteria, stage):
        out = await inner(articles, criteria, stage)
        run.status, run.error = "failed", "Timed out"  # what _expire_stale does
        await db.commit()
        return out

    screener.ascreen_batch = expire_then_screen
    await _run_benchmark(db, run, screener)
    assert run.status == "failed" and run.error == "Timed out"
    assert run.processed < run.total and run.metrics is None


async def test_try_now_and_cancel_for_a_paused_benchmark(client, db):
    run = await _benchmark(db, status="paused", paused_reason="daily_limit")
    run.status = "paused"
    await db.commit()
    with patch("api.benchmarks.run_benchmark") as task:
        resp = await client.post(f"/benchmarks/runs/{run.id}/resume")
    assert resp.status_code == 200 and resp.json()["status"] == "pending"
    task.delay.assert_called_once_with(run.id)
    assert (await client.post(f"/benchmarks/runs/{run.id}/cancel")).status_code == 409
    run.status = "paused"
    await db.commit()
    resp = await client.post(f"/benchmarks/runs/{run.id}/cancel")
    assert resp.status_code == 200 and resp.json()["error"] == "Cancelled"


async def test_paused_benchmark_still_blocks_a_second_run(client, db):
    await _benchmark(db, status="paused")
    ds = (await db.execute(select(BenchmarkDataset).limit(1))).scalar_one()
    resp = await client.post(f"/benchmarks/{ds.slug}/run")
    assert resp.status_code == 409


def test_counter_key_uses_the_pacific_day():
    when = datetime(2026, 12, 30, 7, 30, tzinfo=UTC)  # 23:30 on the 29th in Los Angeles
    assert quota.counter_key("gemini/m", when) == "llm_calls:gemini/m:2026-12-29"


def test_daily_calls_left_comes_from_the_limit(monkeypatch):
    monkeypatch.setattr(settings, "llm_daily_limit", 500)
    monkeypatch.setattr(quota, "calls_used", lambda model=None: 460)
    assert quota.daily_calls() == (460, 40)
    monkeypatch.setattr(settings, "llm_daily_limit", 0)
    assert quota.daily_calls() == (460, None)


def test_resume_time_is_shown_in_the_configured_zone(monkeypatch):
    monkeypatch.setattr(settings, "quota_timezone", "Europe/Zurich")
    when = datetime(2026, 12, 31, 8, 2, tzinfo=UTC)  # 09:02 in Zurich (winter)
    assert quota.paused_message(when).endswith("continues by itself at 09:02.")


def test_the_call_counter_hook_counts_per_model(monkeypatch):
    seen = []
    from litprism.screen import llm

    monkeypatch.setattr(llm, "call_observer", seen.append)
    llm._observe_call("gemini/m")
    assert seen == ["gemini/m"]


async def test_project_has_no_paused_notice_without_a_recipient(db, project_id):
    project = await db.get(Project, project_id)
    await quota.notify_paused(
        db,
        run_id="r",
        user_ids=[],
        project_id=project.id,
        link="/x",
        resume_at=datetime.now(UTC),
        what="x",
    )
    assert await _notices(db) == 0


async def test_ai_quota_endpoint_reports_calls_left(client, monkeypatch):
    monkeypatch.setattr(quota, "calls_used", lambda model=None: 460)
    monkeypatch.setattr(settings, "llm_daily_limit", 500)
    resp = await client.get("/me/ai-quota")
    assert resp.json() == {"daily_calls_used": 460, "daily_calls_left": 40, "rpm_limit": None}

"""Batch mode: submit, poll, store once, second pass, cancel, watchdog, benchmark.

Google is replaced by fakes on `litprism.screen.batch` (submit / check / cancel); no network.
"""

import json
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest_asyncio
from db.engine import get_db
from db.models import (
    Article,
    Base,
    BenchmarkDataset,
    BenchmarkRecord,
    BenchmarkRun,
    Notification,
    ScreeningResult,
    ScreeningRun,
)
from httpx import ASGITransport, AsyncClient
from litprism.screen import batch
from litprism.screen.llm import GeminiConfig
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool
from tasks.batch import (
    _cancel_screening,
    _poll,
    _submit_benchmark,
    _submit_screening,
    plain_google_error,
)
from tasks.watchdog import _run_watchdog

from main import app

CONFIG = GeminiConfig(api_key="k", model="gemini-3.5-flash-lite")
ABSTRACT = "An RCT of adults with Wilson disease."


def reply_text(decision: str = "include") -> str:
    inclusion = "confirmed" if decision == "include" else "refuted"
    return json.dumps(
        {
            "confidence": 0.9,
            "reasoning": "ok",
            "criteria_hits": [
                {
                    "criterion": "RCT",
                    "criterion_type": "inclusion",
                    "assessment": inclusion,
                    "supporting_quote": "RCT",
                    "quote_location": "abstract",
                },
                {
                    "criterion": "Animal study",
                    "criterion_type": "exclusion",
                    "assessment": "refuted",
                    "supporting_quote": "adults",
                    "quote_location": "abstract",
                },
            ],
        }
    )


class FakeGoogle:
    """Stands in for batch.submit / check / cancel."""

    def __init__(self):
        self.jobs: dict[str, batch.JobStatus] = {}
        self.cancelled: list[str] = []
        self.refuse: str | None = None
        self.submitted: list[list[batch.BatchRequest]] = []

    def submit(self, config, requests, *, client=None, label="litprism"):
        if self.refuse:
            raise RuntimeError(self.refuse)
        self.submitted.append(requests)
        parts = batch.split_requests(requests)
        out = []
        for part in parts:
            name = f"batches/{len(self.jobs) + 1}"
            self.jobs[name] = batch.JobStatus("pending")
            out.append(batch.SubmittedJob(name, [r.key for r in part]))
        return out

    def check(self, config, name, keys, *, client=None):
        return self.jobs[name]

    def cancel(self, config, name, *, client=None):
        self.cancelled.append(name)

    def finish(self, name, replies):
        self.jobs[name] = batch.JobStatus("succeeded", replies)


@pytest_asyncio.fixture
async def env(seed_test_users, monkeypatch):
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine.sync_engine, "connect")
    def _fk(dbapi_connection, _record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        await seed_test_users(session)

    async def _get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _get_db
    google = FakeGoogle()
    lock = MagicMock()
    lock.acquire.return_value = True
    coordinator = MagicMock()
    submit_task, cancel_task, bench_task, auto_retry = (MagicMock() for _ in range(4))
    monkeypatch.setattr("config.settings.llm_provider", "gemini")
    monkeypatch.setattr(batch, "submit", google.submit)
    monkeypatch.setattr(batch, "check", google.check)
    monkeypatch.setattr(batch, "cancel", google.cancel)
    with (
        patch("db.engine.AsyncSessionLocal", factory),
        patch("tasks.batch._gemini_config", return_value=CONFIG),
        patch("tasks.batch._poll_lock", return_value=lock),
        patch("tasks.screening.screen_coordinator.delay", coordinator),
        patch("api.screening.screen_coordinator.delay", coordinator),
        patch("api.screening.submit_batch_run.delay", submit_task),
        patch("api.screening.cancel_batch_run.delay", cancel_task),
        patch("api.benchmarks.submit_batch_benchmark.delay", bench_task),
        patch("tasks.screening.auto_retry_failed.apply_async", auto_retry),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
            yield SimpleEnv(
                c, factory, google, coordinator, submit_task, cancel_task, bench_task, auto_retry
            )
    app.dependency_overrides.clear()
    await engine.dispose()


class SimpleEnv:
    def __init__(self, client, factory, google, coordinator, submit, cancel, bench, auto_retry):
        self.client, self.factory, self.google = client, factory, google
        self.coordinator, self.submit_task, self.cancel_task = coordinator, submit, cancel
        self.bench_task, self.auto_retry = bench, auto_retry

    async def run(self, run_id: str) -> ScreeningRun:
        async with self.factory() as s:
            return await s.get(ScreeningRun, run_id)

    async def results(self) -> list[ScreeningResult]:
        async with self.factory() as s:
            return list((await s.scalars(select(ScreeningResult))).all())

    async def notifications(self) -> list[Notification]:
        async with self.factory() as s:
            return list((await s.scalars(select(Notification))).all())


async def _project(env: SimpleEnv, abstracts: dict[str, str | None]) -> tuple[str, dict[str, str]]:
    r = await env.client.post("/projects", json={"name": "Batch", "review_type": "systematic"})
    project_id = r.json()["id"]
    await env.client.post(
        f"/projects/{project_id}/criteria",
        json={"inclusion": ["RCT"], "exclusion": ["Animal study"]},
    )
    ids = {}
    async with env.factory() as s:
        for i, (title, abstract) in enumerate(abstracts.items()):
            a = Article(
                id=str(uuid.uuid4()),
                project_id=project_id,
                title=title,
                abstract=abstract,
                source="upload",
                authors=[],
                created_at=datetime.now(UTC) + timedelta(seconds=i),
            )
            s.add(a)
            ids[title] = a.id
        await s.commit()
    return project_id, ids


async def _start(env: SimpleEnv, project_id: str, **body) -> str:
    resp = await env.client.post(
        f"/projects/{project_id}/screening/run", json={"stage": "abstract", **body}
    )
    assert resp.status_code == 202, resp.text
    return resp.json()["id"]


def _ok(ids, *titles, decision="include"):
    return [batch.BatchReply(f"{ids[t]}|main", text=reply_text(decision)) for t in titles]


# --- API ---------------------------------------------------------------------------------


async def test_batch_needs_a_gemini_model(env, monkeypatch):
    monkeypatch.setattr("config.settings.llm_provider", "openai")
    project_id, _ = await _project(env, {"a": ABSTRACT})
    resp = await env.client.post(f"/projects/{project_id}/screening/run", json={"mode": "batch"})
    assert resp.status_code == 422
    assert resp.json()["detail"] == "Batch needs a Gemini model."
    assert not env.submit_task.called


async def test_live_runs_are_unchanged(env):
    project_id, _ = await _project(env, {"a": ABSTRACT})
    run_id = await _start(env, project_id)
    assert (await env.run(run_id)).mode == "live"
    assert env.coordinator.called and not env.submit_task.called


async def test_a_batch_run_is_submitted_by_its_own_task_and_counts_as_active(env):
    project_id, _ = await _project(env, {"a": ABSTRACT})
    run_id = await _start(env, project_id, mode="batch")
    env.submit_task.assert_called_once_with(run_id)
    assert not env.coordinator.called
    again = await env.client.post(f"/projects/{project_id}/screening/run", json={})
    assert again.status_code == 409


async def test_me_says_whether_batch_is_supported(env):
    assert (await env.client.get("/me")).json()["batch_supported"] is True


# --- submit ------------------------------------------------------------------------------


async def test_submit_sends_one_request_per_abstract_and_stores_no_abstract_at_once(env):
    project_id, ids = await _project(env, {"a": ABSTRACT, "b": ABSTRACT, "none": None})
    run_id = await _start(env, project_id, mode="batch")
    await _submit_screening(run_id)

    assert [r.article_id for r in env.google.submitted[0]] == [ids["a"], ids["b"]]
    run = await env.run(run_id)
    assert run.status == "running" and run.batch_submitted_at is not None
    assert run.batch_jobs[0]["request_count"] == 2 and run.batch_waiting
    rows = await env.results()
    assert [(r.article_id, r.decision) for r in rows] == [(ids["none"], "uncertain")]

    out = (await env.client.get(f"/projects/{project_id}/screening/runs/{run_id}")).json()
    assert out["mode"] == "batch" and out["batch_waiting"] is True
    assert out["batch_jobs"] == [{"name": "batches/1", "state": "pending", "request_count": 2}]


async def test_submit_twice_sends_once(env):
    project_id, _ = await _project(env, {"a": ABSTRACT})
    run_id = await _start(env, project_id, mode="batch")
    await _submit_screening(run_id)
    await _submit_screening(run_id)
    assert len(env.google.submitted) == 1


async def test_google_refusing_fails_the_run_with_its_reason(env):
    project_id, _ = await _project(env, {"a": ABSTRACT})
    run_id = await _start(env, project_id, mode="batch")
    env.google.refuse = "403 PERMISSION_DENIED: Batch API is not enabled for this key"
    await _submit_screening(run_id)

    run = await env.run(run_id)
    assert run.status == "failed"
    assert "not enabled for this key" in run.batch_error
    notes = await env.notifications()
    assert [n.kind for n in notes] == ["screening_failed"]
    # and the person can screen normally right away
    assert (
        await env.client.post(f"/projects/{project_id}/screening/run", json={})
    ).status_code == 202


def test_plain_google_error_drops_json_noise():
    text = "400 INVALID_ARGUMENT. {'error': {'code': 400, 'message': 'Quota exceeded for batch'}}"
    assert plain_google_error(RuntimeError(text)).endswith("Quota exceeded for batch")


async def test_all_records_without_abstract_completes_without_a_request(env):
    project_id, _ = await _project(env, {"none": None})
    run_id = await _start(env, project_id, mode="batch")
    await _submit_screening(run_id)
    assert not env.google.submitted
    assert (await env.run(run_id)).status == "completed"


# --- poll --------------------------------------------------------------------------------


async def test_poll_waits_while_google_is_working(env):
    project_id, _ = await _project(env, {"a": ABSTRACT})
    run_id = await _start(env, project_id, mode="batch")
    await _submit_screening(run_id)
    env.google.jobs["batches/1"] = batch.JobStatus("running")
    await _poll()
    run = await env.run(run_id)
    assert run.status == "running" and run.batch_jobs[0]["state"] == "running"
    assert run.batch_checked_at is not None and run.batch_waiting
    assert not await env.results()


async def test_poll_stores_results_once_completes_and_notifies(env):
    project_id, ids = await _project(env, {"a": ABSTRACT, "b": ABSTRACT, "none": None})
    run_id = await _start(env, project_id, mode="batch")
    await _submit_screening(run_id)
    env.google.finish("batches/1", _ok(ids, "a") + _ok(ids, "b", decision="exclude"))

    await _poll()
    await _poll()  # a second tick (or a double dispatch) stores nothing twice

    run = await env.run(run_id)
    assert run.status == "completed" and run.screened_count == 3 and run.error_count == 0
    decisions = {r.article_id: r.decision for r in await env.results()}
    assert decisions == {ids["a"]: "include", ids["b"]: "exclude", ids["none"]: "uncertain"}
    notes = await env.notifications()
    assert [n.kind for n in notes] == ["batch_done"]
    assert "finished" in notes[0].title


async def test_failed_job_records_go_through_the_live_pass(env):
    project_id, ids = await _project(env, {"a": ABSTRACT, "b": ABSTRACT})
    run_id = await _start(env, project_id, mode="batch")
    # two jobs: shrink the job size so each article gets its own
    with patch("litprism.screen.batch.MAX_REQUESTS_PER_JOB", 1):
        await _submit_screening(run_id)
    assert len((await env.run(run_id)).batch_jobs) == 2
    env.google.finish("batches/1", _ok(ids, "a"))
    env.google.jobs["batches/2"] = batch.JobStatus("expired")

    await _poll()

    run = await env.run(run_id)
    assert [j["state"] for j in run.batch_jobs] == ["succeeded", "expired"]
    assert run.status == "running" and not run.batch_waiting
    env.coordinator.assert_called_once_with(run_id)  # the live pass picks up record b
    assert [r.article_id for r in await env.results()] == [ids["a"]]


async def test_a_transient_per_request_error_gets_the_automatic_second_pass(env):
    project_id, ids = await _project(env, {"a": ABSTRACT, "b": ABSTRACT})
    run_id = await _start(env, project_id, mode="batch")
    await _submit_screening(run_id)
    env.google.finish(
        "batches/1",
        _ok(ids, "a") + [batch.BatchReply(f"{ids['b']}|main", error="503 model overloaded")],
    )
    await _poll()

    run = await env.run(run_id)
    assert run.status == "running" and run.error_count == 1 and run.auto_retry_done
    env.auto_retry.assert_called_once()
    rows = {r.article_id: r.decision for r in await env.results()}
    assert rows == {ids["a"]: "include", ids["b"]: "error"}


async def test_an_unparsable_reply_is_a_tombstone_not_a_crash(env):
    project_id, ids = await _project(env, {"a": ABSTRACT, "b": ABSTRACT})
    run_id = await _start(env, project_id, mode="batch")
    await _submit_screening(run_id)
    env.google.finish(
        "batches/1", _ok(ids, "a") + [batch.BatchReply(f"{ids['b']}|main", text="garbage")]
    )
    await _poll()
    run = await env.run(run_id)
    assert run.error_count == 1 and run.screened_count == 2


# --- coordinator, watchdog, cancel ---------------------------------------------------------


async def test_the_coordinator_leaves_a_batch_run_that_is_with_google(env):
    from tasks.screening import _dispatch_unscreened

    project_id, _ = await _project(env, {"a": ABSTRACT})
    run_id = await _start(env, project_id, mode="batch")
    await _submit_screening(run_id)
    with patch("tasks.screening.screen_chunk.delay") as chunk:
        await _dispatch_unscreened(run_id)
    assert not chunk.called and (await env.run(run_id)).status == "running"


async def test_the_watchdog_skips_batch_runs(env):
    project_id, _ = await _project(env, {"a": ABSTRACT})
    run_id = await _start(env, project_id, mode="batch")
    await _submit_screening(run_id)
    async with env.factory() as s:
        run = await s.get(ScreeningRun, run_id)
        run.started_at = datetime.now(UTC) - timedelta(hours=5)
        run.created_at = datetime.now(UTC) - timedelta(hours=5)
        await s.commit()
    redis_client = MagicMock()
    redis_client.llen.return_value = 0
    with (
        patch("redis.from_url", return_value=redis_client),
        patch("tasks.watchdog._in_flight_task_args", return_value=[]),
    ):
        await _run_watchdog()
    assert not env.coordinator.called


async def test_cancel_cancels_the_jobs_and_leaves_records_unscreened(env):
    project_id, _ = await _project(env, {"a": ABSTRACT})
    run_id = await _start(env, project_id, mode="batch")
    await _submit_screening(run_id)
    resp = await env.client.post(f"/projects/{project_id}/screening/runs/{run_id}/cancel")
    assert resp.status_code == 200 and resp.json()["status"] == "cancelled"
    env.cancel_task.assert_called_once_with(run_id)

    await _cancel_screening(run_id)
    assert env.google.cancelled == ["batches/1"]
    assert (await env.run(run_id)).batch_jobs[0]["state"] == "cancelled"
    await _poll()  # a cancelled run is never polled again
    assert not await env.results()
    # a new run (live) can take the records
    assert (
        await env.client.post(f"/projects/{project_id}/screening/run", json={})
    ).status_code == 202


# --- benchmark ---------------------------------------------------------------------------


async def _dataset(env: SimpleEnv) -> str:
    async with env.factory() as s:
        ds = BenchmarkDataset(
            slug="demo",
            name="Demo",
            description="d",
            criteria={"inclusion": ["RCT"], "exclusion": ["Animal study"]},
            record_count=3,
            relevant_count=1,
        )
        s.add(ds)
        await s.flush()
        s.add_all(
            [
                BenchmarkRecord(dataset_id=ds.id, title="r1", abstract=ABSTRACT, label=True),
                BenchmarkRecord(dataset_id=ds.id, title="r2", abstract=ABSTRACT, label=False),
                BenchmarkRecord(dataset_id=ds.id, title="r3", abstract=None, label=False),
            ]
        )
        await s.commit()
    return "demo"


async def test_benchmark_batch_422_for_other_providers_and_escalation(env, monkeypatch):
    slug = await _dataset(env)
    bad = await env.client.post(
        f"/benchmarks/{slug}/run", json={"mode": "batch", "strategy": "escalate"}
    )
    assert bad.status_code == 422
    monkeypatch.setattr("config.settings.llm_provider", "openai")
    resp = await env.client.post(f"/benchmarks/{slug}/run", json={"mode": "batch"})
    assert resp.status_code == 422 and resp.json()["detail"] == "Batch needs a Gemini model."


async def test_benchmark_batch_runs_to_a_scored_result_and_notifies(env):
    slug = await _dataset(env)
    resp = await env.client.post(f"/benchmarks/{slug}/run", json={"mode": "batch"})
    assert resp.status_code == 202 and resp.json()["mode"] == "batch"
    run_id = resp.json()["id"]
    env.bench_task.assert_called_once_with(run_id)

    await _submit_benchmark(run_id)
    async with env.factory() as s:
        run = await s.get(BenchmarkRun, run_id)
        assert run.status == "running" and run.batch_jobs[0]["request_count"] == 2
        recs = {r.title: r.id for r in await s.scalars(select(BenchmarkRecord))}
    env.google.finish(
        "batches/1",
        [
            batch.BatchReply(f"{recs['r1']}|main", text=reply_text("include")),
            batch.BatchReply(f"{recs['r2']}|main", text=reply_text("exclude")),
        ],
    )
    await _poll()

    async with env.factory() as s:
        run = await s.get(BenchmarkRun, run_id)
    assert run.status == "completed" and run.metrics["recall"] == 1.0
    assert run.metrics["errors"] == 0
    notes = await env.notifications()
    assert [n.kind for n in notes] == ["batch_done"]


async def test_a_waiting_batch_benchmark_is_not_expired_after_the_live_timeout(env):
    slug = await _dataset(env)
    run_id = (await env.client.post(f"/benchmarks/{slug}/run", json={"mode": "batch"})).json()["id"]
    async with env.factory() as s:
        run = await s.get(BenchmarkRun, run_id)
        run.created_at = datetime.now(UTC) - timedelta(hours=3)
        await s.commit()
    listed = await env.client.get("/benchmarks")
    assert listed.status_code == 200
    async with env.factory() as s:
        assert (await s.get(BenchmarkRun, run_id)).status == "pending"

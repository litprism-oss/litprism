"""Batch mode: screening and benchmark runs sent to Google's Batch API.

Flow: a submit task builds the requests and creates the jobs; a beat task (`poll_batches`,
every 5 minutes) checks the jobs and stores answers as they arrive; when every job is final,
anything not answered goes through the normal live path (the automatic second pass), and the
run completes with a `batch_done` notification.

The google SDK calls are blocking, so they run in a thread. Everything here is idempotent: a
job is marked `stored` only after its answers are committed, and results go in through
`insert_result_once`.
"""

import asyncio
import logging
import re
from datetime import UTC, datetime

from tasks._async import run_async
from tasks.celery_app import celery_app

logger = logging.getLogger(__name__)

_POLL_LOCK_TTL_SECONDS = 240
BATCH_ERROR_PREFIX = "Google would not take the batch: "


def plain_google_error(exc: BaseException) -> str:
    """Google's refusal in plain words (no stack trace, no JSON), always saying who refused."""
    text = re.sub(r"\s+", " ", str(exc) or repr(exc))
    match = re.search(r"'message': '([^']+)'", text) or re.search(r'"message": "([^"]+)"', text)
    message = match.group(1) if match else text
    return (BATCH_ERROR_PREFIX + message)[:500]


def _is_final(job: dict) -> bool:
    return job.get("state") in ("succeeded", "failed", "cancelled", "expired")


def _gemini_config():
    from litprism.screen.batch import supports_batch
    from litprism.screen.llm import from_env

    config = from_env()
    if not supports_batch(config):
        raise ValueError("Batch needs a Gemini model.")
    return config


# ---------------------------------------------------------------------------
# Screening runs
# ---------------------------------------------------------------------------


@celery_app.task
def submit_batch_run(screening_run_id: str) -> None:
    run_async(_submit_screening(screening_run_id))


@celery_app.task
def cancel_batch_run(screening_run_id: str) -> None:
    run_async(_cancel_screening(screening_run_id))


@celery_app.task
def poll_batches() -> None:
    run_async(_poll())


async def _fail_screening(db, run, message: str) -> None:
    from services import activity, notifications

    run.status = "failed"
    run.batch_error = message
    run.completed_at = datetime.now(UTC)
    await activity.record(
        db,
        run.project_id,
        activity.SCREENING_FAILED,
        f"Batch screening could not start: {message}",
        detail={"run_id": run.id, "stage": run.stage, "mode": "batch"},
    )
    await db.commit()
    try:
        recipients = await notifications.project_recipients(db, run.project_id)
        await notifications.notify(
            db,
            user_ids=recipients,
            project_id=run.project_id,
            kind=notifications.SCREENING_FAILED,
            title="Batch screening could not start",
            body=message + " You can screen normally instead.",
            link=f"/projects/{run.project_id}/screening",
            dedupe_id=run.id,
        )
    except Exception:  # noqa: BLE001
        logger.warning("Could not notify about run %s", run.id, exc_info=True)


async def _submit_screening(run_id: str) -> None:
    import uuid

    from db.engine import AsyncSessionLocal
    from db.models import Criteria, Project, ScreeningRun
    from litprism.screen import batch
    from litprism.screen.criteria import Criteria as ScreenCriteria
    from litprism.screen.models import ReviewType as ScreenReviewType
    from litprism.screen.prompts import PROMPT_VERSION
    from litprism.screen.screener import model_name
    from services.screening import get_unscreened_articles, insert_result_once

    from tasks.screening import _add_progress, _publish_progress

    async with AsyncSessionLocal() as db:
        run = await db.get(ScreeningRun, run_id)
        if run is None or run.mode != "batch" or run.status not in ("pending", "running"):
            return
        if run.batch_submitted_at is not None:
            return  # already submitted: a re-dispatched task must not send it twice
        try:
            config = _gemini_config()
            criteria = await db.get(Criteria, run.criteria_id)
            project = await db.get(Project, run.project_id)
            articles = await get_unscreened_articles(run.project_id, run.criteria_id, db)
            screen_criteria = ScreenCriteria(
                review_type=ScreenReviewType(project.review_type),
                inclusion=criteria.inclusion,
                exclusion=criteria.exclusion,
            )
            requests = batch.build_requests(articles, screen_criteria, run.stage)
            jobs = (
                await asyncio.to_thread(
                    batch.submit, config, requests, label=f"litprism-{run_id[:8]}"
                )
                if requests
                else []
            )
        except Exception as exc:  # noqa: BLE001 - Google refused, or the key cannot batch
            logger.warning("Batch submit failed for run %s", run_id, exc_info=True)
            await _fail_screening(db, run, plain_google_error(exc))
            return

        now = datetime.now(UTC)
        run.status = "running"
        run.started_at = run.started_at or now
        run.batch_submitted_at = now
        run.batch_checked_at = now
        run.batch_jobs = [
            {
                "name": j.name,
                "state": "pending",
                "request_count": len(j.keys),
                "keys": j.keys,
                "stored": False,
            }
            for j in jobs
        ]
        await db.commit()

        # Records with no abstract need no request: they get their result right away.
        written = 0
        decisions: list[tuple[str, str, float]] = []
        for article in articles:
            if article.abstract is not None:
                continue
            written += await insert_result_once(
                db,
                {
                    "id": str(uuid.uuid4()),
                    "article_id": article.id,
                    "project_id": run.project_id,
                    "criteria_id": run.criteria_id,
                    "screening_run_id": run.id,
                    "stage": run.stage,
                    "decision": "uncertain",
                    "confidence": 0.0,
                    "reasoning": "No abstract available — routed to full-text review",
                    "criteria_hits": [],
                    "model_used": model_name(config),
                    "llm_provider": config.provider,
                    "screened_at": now,
                    "prompt_version": PROMPT_VERSION,
                },
            )
            decisions.append((article.id, "uncertain", 0.0))
        if decisions:
            after = await _add_progress(db, run.id, done=written, failed=0)
            _publish_progress(run, after, decisions, [])
        if not jobs:
            await _finalize_screening(db, run_id)


async def _cancel_screening(run_id: str) -> None:
    from db.engine import AsyncSessionLocal
    from db.models import ScreeningRun
    from litprism.screen import batch

    async with AsyncSessionLocal() as db:
        run = await db.get(ScreeningRun, run_id)
        if run is None or run.mode != "batch":
            return
        try:
            config = _gemini_config()
        except Exception:  # noqa: BLE001
            return
        jobs = [dict(j) for j in run.batch_jobs or []]
        for job in jobs:
            if _is_final(job):
                continue
            try:
                await asyncio.to_thread(batch.cancel, config, job["name"])
            except Exception:  # noqa: BLE001 - already finished or gone: nothing to cancel
                logger.warning("Could not cancel batch job %s", job["name"], exc_info=True)
            job["state"] = "cancelled"
        run.batch_jobs = jobs
        await db.commit()


def _poll_lock():
    import redis as redis_lib
    from config import settings

    r = redis_lib.from_url(settings.celery_broker_url)
    return r.lock("litprism:batch-poller", timeout=_POLL_LOCK_TTL_SECONDS)


async def _poll() -> None:
    import contextlib

    from db.engine import AsyncSessionLocal
    from db.models import BenchmarkRun, ScreeningRun
    from redis.exceptions import LockError
    from sqlalchemy import select

    lock = _poll_lock()
    if not lock.acquire(blocking=False):
        return
    try:
        async with AsyncSessionLocal() as db:
            screening_ids = list(
                (
                    await db.scalars(
                        select(ScreeningRun.id).where(
                            ScreeningRun.mode == "batch", ScreeningRun.status == "running"
                        )
                    )
                ).all()
            )
            benchmark_ids = list(
                (
                    await db.scalars(
                        select(BenchmarkRun.id).where(
                            BenchmarkRun.mode == "batch", BenchmarkRun.status == "running"
                        )
                    )
                ).all()
            )
        for run_id in screening_ids:
            try:
                await poll_screening_run(run_id)
            except Exception:  # noqa: BLE001 - one bad run must not stop the others
                logger.warning("Polling batch run %s failed", run_id, exc_info=True)
        for run_id in benchmark_ids:
            try:
                await poll_benchmark_run(run_id)
            except Exception:  # noqa: BLE001
                logger.warning("Polling batch benchmark %s failed", run_id, exc_info=True)
    finally:
        with contextlib.suppress(LockError):
            lock.release()


async def poll_screening_run(run_id: str) -> None:
    """Check a run's jobs, store the answers of those that finished, and finalize when all
    jobs are final."""
    from db.engine import AsyncSessionLocal
    from db.models import ScreeningRun
    from litprism.screen import batch

    async with AsyncSessionLocal() as db:
        run = await db.get(ScreeningRun, run_id)
        if run is None or run.mode != "batch" or run.status != "running":
            return
        if not run.batch_jobs:
            return
        config = _gemini_config()
        jobs = [dict(j) for j in run.batch_jobs]
        handled_now = False
        for job in jobs:
            if job.get("stored"):
                continue
            try:
                status = await asyncio.to_thread(batch.check, config, job["name"], job["keys"])
            except Exception:  # noqa: BLE001 - a network blip: look again in 5 minutes
                logger.warning("Could not check batch job %s", job["name"], exc_info=True)
                continue
            job["state"] = status.state
            if status.state == "succeeded":
                await _store_screening_replies(db, run, status.replies)
                job["stored"] = True
                handled_now = True
            elif status.final:  # failed, expired or cancelled: its records go to the live pass
                job["stored"] = True
                handled_now = True
        run = await db.get(ScreeningRun, run_id)
        await db.refresh(run)
        if run.status != "running":
            return  # cancelled while we were looking
        run.batch_jobs = jobs
        run.batch_checked_at = datetime.now(UTC)
        await db.commit()
        if handled_now and all(j.get("stored") for j in jobs):
            await _finalize_screening(db, run_id)


async def _store_screening_replies(db, run, replies) -> None:
    import uuid

    from db.models import Article, Criteria, Project
    from litprism.screen import batch
    from litprism.screen.criteria import Criteria as ScreenCriteria
    from litprism.screen.models import ReviewType as ScreenReviewType
    from litprism.screen.prompts import PROMPT_VERSION
    from services.screening import insert_result_once, write_tombstone
    from sqlalchemy import select

    from tasks.screening import _add_progress, _exc_str, _publish_progress

    config = _gemini_config()
    ids = {r.key.rpartition("|")[0] for r in replies}
    articles = {
        a.id: a for a in (await db.scalars(select(Article).where(Article.id.in_(ids)))).all()
    }
    criteria = await db.get(Criteria, run.criteria_id)
    project = await db.get(Project, run.project_id)
    screen_criteria = ScreenCriteria(
        review_type=ScreenReviewType(project.review_type),
        inclusion=criteria.inclusion,
        exclusion=criteria.exclusion,
    )
    results, errors = batch.parse(config, replies, articles, screen_criteria, run.stage)

    now = datetime.now(UTC)
    written = 0
    decisions: list[tuple[str, str, float]] = []
    for result in results:
        written += await insert_result_once(
            db,
            {
                "id": str(uuid.uuid4()),
                "article_id": result.article_id,
                "project_id": run.project_id,
                "criteria_id": run.criteria_id,
                "screening_run_id": run.id,
                "stage": result.stage,
                "decision": result.decision,
                "confidence": result.confidence,
                "reasoning": result.reasoning,
                "criteria_hits": [h.model_dump() for h in result.criteria_hits],
                "model_used": result.model_used,
                "llm_provider": result.llm_provider,
                "screened_at": now,
                "prompt_version": PROMPT_VERSION,
                "temperature": result.temperature,
                "seed": result.seed,
            },
        )
        decisions.append((result.article_id, result.decision, result.confidence))
    await db.commit()
    failed = 0
    failures: list[tuple[str, str]] = []
    for error in errors:
        if await write_tombstone(
            error.article_id,
            run.project_id,
            run.criteria_id,
            _exc_str(error.cause),
            db,
            screening_run_id=run.id,
            stage=run.stage,
        ):
            failed += 1
        failures.append((error.article_id, type(error.cause).__name__))
    after = await _add_progress(db, run.id, done=written + failed, failed=failed)
    _publish_progress(run, after, decisions, failures)


async def _finalize_screening(db, run_id: str) -> None:
    """Every job is final. Records still without an answer (failed or expired jobs) go through
    the normal live path; with none left, the run completes (after the automatic second pass
    for transient errors) and the owner is notified."""
    from db.models import ScreeningRun
    from services.screening import get_unscreened_articles

    from tasks.screening import _maybe_complete_run, screen_coordinator

    db.expire_all()
    run = await db.get(ScreeningRun, run_id)
    if run is None or run.status != "running":
        return
    remaining = await get_unscreened_articles(run.project_id, run.criteria_id, db)
    if remaining:
        screen_coordinator.delay(run_id)
    else:
        await _maybe_complete_run(run.id, run.project_id, run.criteria_id, run.stage, db)


# ---------------------------------------------------------------------------
# Benchmark runs
# ---------------------------------------------------------------------------


@celery_app.task
def submit_batch_benchmark(run_id: str) -> None:
    run_async(_submit_benchmark(run_id))


def _benchmark_plan(run, ds, records):
    """The requests of a benchmark batch run and the records held out of scoring. Deterministic,
    so the poller can rebuild it instead of storing it."""
    from litprism.screen import batch
    from litprism.screen.criteria import Criteria
    from litprism.screen.llm import SEED
    from litprism.screen.strategies import pick_examples
    from services.benchmarks import as_article

    articles = [as_article(r) for r in records]
    wording = run.criteria or ds.criteria  # a variant, else the published wording
    criteria = Criteria(inclusion=wording["inclusion"], exclusion=wording["exclusion"])
    held_out: set[str] = set()
    examples = None
    to_screen = articles
    if run.strategy == "few-shot":
        labels = {r.id: r.label for r in records}
        shots = pick_examples(articles, labels, SEED)
        held_out = {a.id for a in shots}
        examples = [
            (a.title, a.abstract or "", "include" if labels[a.id] else "exclude") for a in shots
        ]
        to_screen = [a for a in articles if a.id not in held_out]
    requests = batch.build_requests(
        to_screen, criteria, "abstract", run.strategy, examples=examples
    )
    return articles, criteria, to_screen, requests, held_out


async def _submit_benchmark(run_id: str) -> None:
    from db.engine import AsyncSessionLocal
    from db.models import BenchmarkDataset, BenchmarkRecord, BenchmarkRun
    from litprism.screen import batch
    from litprism.screen.llm import with_model
    from sqlalchemy import select

    async with AsyncSessionLocal() as db:
        run = await db.get(BenchmarkRun, run_id)
        if run is None or run.mode != "batch" or run.status not in ("pending", "running"):
            return
        if run.batch_submitted_at is not None:
            return
        try:
            config = with_model(_gemini_config(), run.model)
            ds = await db.get(BenchmarkDataset, run.dataset_id)
            records = list(
                (
                    await db.execute(
                        select(BenchmarkRecord).where(BenchmarkRecord.dataset_id == ds.id)
                    )
                ).scalars()
            )
            _, _, _, requests, _ = _benchmark_plan(run, ds, records)
            jobs = await asyncio.to_thread(
                batch.submit, config, requests, label=f"litprism-bench-{run_id[:8]}"
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning("Batch submit failed for benchmark %s", run_id, exc_info=True)
            run.status = "failed"
            run.error = plain_google_error(exc)
            run.completed_at = datetime.now(UTC)
            await db.commit()
            return
        now = datetime.now(UTC)
        run.status, run.total, run.processed = "running", len(records), 0
        run.batch_submitted_at = run.batch_checked_at = now
        run.calls = len(requests)
        run.batch_jobs = [
            {
                "name": j.name,
                "state": "pending",
                "request_count": len(j.keys),
                "keys": j.keys,
                "stored": False,
            }
            for j in jobs
        ]
        await db.commit()


async def poll_benchmark_run(run_id: str) -> None:
    from db.engine import AsyncSessionLocal
    from db.models import BenchmarkRun
    from litprism.screen import batch
    from litprism.screen.llm import with_model

    async with AsyncSessionLocal() as db:
        run = await db.get(BenchmarkRun, run_id)
        if run is None or run.mode != "batch" or run.status != "running" or not run.batch_jobs:
            return
        config = with_model(_gemini_config(), run.model)
        jobs = [dict(j) for j in run.batch_jobs]
        replies: list = []
        for job in jobs:
            if job.get("state") in ("failed", "cancelled", "expired"):
                continue
            try:
                status = await asyncio.to_thread(batch.check, config, job["name"], job["keys"])
            except Exception:  # noqa: BLE001
                logger.warning("Could not check batch job %s", job["name"], exc_info=True)
                continue
            job["state"] = status.state
            replies += status.replies
        run.batch_jobs = jobs
        run.batch_checked_at = datetime.now(UTC)
        await db.commit()
        if all(_is_final(j) for j in jobs):
            await _complete_benchmark(db, run, config, replies)


async def _complete_benchmark(db, run, config, replies) -> None:
    from db.models import BenchmarkDataset, BenchmarkRecord
    from litprism.screen import batch
    from services.benchmarks import score
    from sqlalchemy import select

    ds = await db.get(BenchmarkDataset, run.dataset_id)
    records = list(
        (
            await db.execute(select(BenchmarkRecord).where(BenchmarkRecord.dataset_id == ds.id))
        ).scalars()
    )
    articles, criteria, to_screen, requests, held_out = _benchmark_plan(run, ds, records)
    by_id = {a.id: a for a in articles}
    results, errors = batch.parse(config, replies, by_id, criteria, "abstract", run.strategy)
    answered = {r.article_id for r in results} | {e.article_id for e in errors}
    # Records whose job failed or expired got no reply at all: they count as errors too.
    missing = {r.article_id for r in requests} - answered
    results += [
        batch.no_abstract_result(config, a, "abstract") for a in to_screen if a.abstract is None
    ]
    if requests and not answered:
        run.status = "failed"
        run.error = "Google did not return answers for this batch (it failed or expired)."
    else:
        run.metrics = score(
            results,
            {r.id: r.label for r in records},
            len(errors) + len(missing),
            {r.id: r.title for r in records},
        )
        run.excluded_from_scoring = len(held_out)
        run.model_used = config.model
        run.processed = len(records)
        run.status = "completed"
    run.completed_at = datetime.now(UTC)
    if run.batch_submitted_at:
        started = run.batch_submitted_at
        if started.tzinfo is None:
            started = started.replace(tzinfo=UTC)
        run.duration_seconds = round((run.completed_at - started).total_seconds(), 1)
    await db.commit()
    await _notify_benchmark(db, run, ds)


async def _notify_benchmark(db, run, ds) -> None:
    from services import notifications

    if not run.owner_id:
        return
    name = ds.name if ds else "Benchmark"
    if run.status == "completed":
        title = f"Batch benchmark finished: {name} · {run.strategy}"
        recall = (run.metrics or {}).get("recall")
        body = f"Recall {recall:.0%}. " if isinstance(recall, int | float) else ""
        body += f"Took {notifications.took(run.duration_seconds)}."
    else:
        title = f"Batch benchmark failed: {name} · {run.strategy}"
        body = run.error or "The run stopped with an error."
    await notifications.notify(
        db,
        user_ids=[run.owner_id],
        project_id=None,
        kind=notifications.BATCH_DONE,
        title=title,
        body=body,
        link="/benchmarks",
        duration_seconds=run.duration_seconds,
        dedupe_id=run.id,
    )

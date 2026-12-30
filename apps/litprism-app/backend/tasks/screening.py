import contextlib
import logging

from celery.exceptions import MaxRetriesExceededError
from sqlalchemy.ext.asyncio import AsyncSession

from tasks._async import run_async
from tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


def _exc_str(exc: BaseException) -> str:
    msg = str(exc)
    return msg if msg else repr(exc)


@celery_app.task
def screen_coordinator(screening_run_id: str) -> None:
    run_async(_run_coordinator(screening_run_id))


# Coordinating is a few queries + dispatches; the TTL only matters if a worker dies holding it.
_COORDINATOR_LOCK_TTL_SECONDS = 60


def _coordinator_lock(screening_run_id: str):
    import redis as redis_lib
    from config import settings

    r = redis_lib.from_url(settings.celery_broker_url)
    return r.lock(
        f"litprism:screen-coordinator:{screening_run_id}",
        timeout=_COORDINATOR_LOCK_TTL_SECONDS,
    )


async def _run_coordinator(screening_run_id: str) -> None:
    """
    Two coordinators for the same run would each chunk the same unscreened set and
    screen every article twice — so only one may run at a time.
    """
    from redis.exceptions import LockError

    lock = _coordinator_lock(screening_run_id)
    if not lock.acquire(blocking=False):
        return
    try:
        await _dispatch_unscreened(screening_run_id)
    finally:
        with contextlib.suppress(LockError):  # expired under us — nothing to release
            lock.release()


async def _dispatch_unscreened(screening_run_id: str) -> None:
    from datetime import UTC, datetime

    from db.engine import AsyncSessionLocal
    from db.models import ScreeningRun
    from services.screening import get_unscreened_articles

    async with AsyncSessionLocal() as db:
        run = await db.get(ScreeningRun, screening_run_id)
        if not run or run.status in ("completed", "cancelled", "paused"):
            return
        if run.batch_waiting:
            return  # still with Google; the poller continues the run when the jobs are final

        if run.stage == "fulltext":
            from services.screening import get_fulltext_eligible_articles

            unscreened = await get_fulltext_eligible_articles(
                run.project_id, db, criteria_id=run.criteria_id
            )
        else:
            unscreened = await get_unscreened_articles(run.project_id, run.criteria_id, db)

        if not unscreened:
            run.status = "completed"
            run.completed_at = datetime.now(UTC)
            await db.commit()
            await _assign_spotcheck(db, run)
            await _publish_complete(db, run)
            await _record_finished(db, run)
            await _notify_finished(db, screening_run_id)
            return

        now = datetime.now(UTC)
        if run.status == "pending":
            run.started_at = now
        else:
            run.resumed_at = now
        run.status = "running"
        await db.commit()

        chunk_size = run.chunk_size or 50
        chunks = [[a.id for a in unscreened[:chunk_size]]]

    # One chunk at a time per run: each finished chunk dispatches the next (_dispatch_next_chunk),
    # so at most LLM_CONCURRENCY calls are in flight and a busy provider is not hammered.
    screen_chunk.delay(screening_run_id, chunks[0])


@celery_app.task(bind=True, max_retries=3, default_retry_delay=10)
def screen_chunk(self, screening_run_id: str, article_ids: list[str]) -> None:
    try:
        run_async(_run_chunk(screening_run_id, article_ids))
    except Exception as exc:
        try:
            raise self.retry(exc=exc)
        except MaxRetriesExceededError:
            run_async(_write_chunk_tombstones(screening_run_id, article_ids, _exc_str(exc)))


async def _run_chunk(screening_run_id: str, article_ids: list[str]) -> None:
    import uuid
    from datetime import UTC, datetime

    from db.engine import AsyncSessionLocal
    from db.models import Article, Criteria, Project, ScreeningResult, ScreeningRun
    from litprism.screen.criteria import Criteria as ScreenCriteria
    from litprism.screen.models import ReviewType as ScreenReviewType
    from litprism.screen.prompts import PROMPT_VERSION
    from litprism.screen.screener import Screener
    from services.screening import insert_result_once, write_tombstone
    from sqlalchemy import select

    async with AsyncSessionLocal() as db:
        run = await db.get(ScreeningRun, screening_run_id)
        if not run or run.status in ("completed", "cancelled", "paused"):
            return

        criteria = await db.get(Criteria, run.criteria_id)
        project = await db.get(Project, run.project_id)

        # Idempotency: skip articles already screened at this stage under this criteria version.
        already = set(
            (
                await db.scalars(
                    select(ScreeningResult.article_id)
                    .where(ScreeningResult.article_id.in_(article_ids))
                    .where(ScreeningResult.criteria_id == run.criteria_id)
                    .where(ScreeningResult.stage == run.stage)
                )
            ).all()
        )
        remaining_ids = [aid for aid in article_ids if aid not in already]

        if not remaining_ids:
            # Duplicate/late chunk: nothing to do, but the run may still need closing.
            await _maybe_complete_run(run.id, run.project_id, run.criteria_id, run.stage, db)
            await _dispatch_next_chunk(db, run.id)
            return

        articles = list(
            (await db.scalars(select(Article).where(Article.id.in_(remaining_ids)))).all()
        )

        screen_criteria = ScreenCriteria(
            review_type=ScreenReviewType(project.review_type),
            inclusion=criteria.inclusion,
            exclusion=criteria.exclusion,
        )

        screener = Screener.from_env()

        if run.stage == "fulltext":
            screenable, no_fulltext = _prepare_fulltext_articles(articles)
        else:
            screenable, no_fulltext = articles, []

        from litprism.screen.llm import DailyQuotaExceeded

        try:
            results, errors = await screener.ascreen_batch(
                screenable, screen_criteria, stage=run.stage
            )
        except DailyQuotaExceeded as quota:
            await _pause_for_daily_limit(db, run, quota)
            return

        now = datetime.now(UTC)
        decisions: list[tuple[str, str, float]] = []  # announced to the browser after the commit
        failures: list[tuple[str, str]] = []
        written = 0  # rows this chunk really inserted (a concurrent chunk may have won some)

        # Write immediate uncertain results for articles with no full text.
        for article in no_fulltext:
            model_used = (
                screener._config.azure_deployment  # type: ignore[attr-defined]
                if hasattr(screener._config, "azure_deployment")
                else screener._config.model  # type: ignore[union-attr]
            )
            written += await insert_result_once(
                db,
                {
                    "id": str(uuid.uuid4()),
                    "article_id": article.id,
                    "project_id": run.project_id,
                    "criteria_id": run.criteria_id,
                    "screening_run_id": run.id,
                    "stage": "fulltext",
                    "decision": "uncertain",
                    "confidence": 0.0,
                    "reasoning": "No full text available for screening.",
                    "criteria_hits": [],
                    "model_used": model_used,
                    "llm_provider": screener._config.provider,  # type: ignore[union-attr]
                    "screened_at": now,
                    "prompt_version": PROMPT_VERSION,
                },
            )
            decisions.append((article.id, "uncertain", 0.0))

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

        from litellm import ContentPolicyViolationError

        policy_errors = [e for e in errors if isinstance(e.cause, ContentPolicyViolationError)]
        real_errors = [e for e in errors if not isinstance(e.cause, ContentPolicyViolationError)]

        # Content policy violations are deterministic — route to uncertain instead of error.
        policy_reasoning = (
            "Full text flagged by content filter — needs manual review."
            if run.stage == "fulltext"
            else "Abstract flagged by content filter — routed to full-text review."
        )
        for error in policy_errors:
            written += await insert_result_once(
                db,
                {
                    "id": str(uuid.uuid4()),
                    "article_id": error.article_id,
                    "project_id": run.project_id,
                    "criteria_id": run.criteria_id,
                    "screening_run_id": run.id,
                    "stage": run.stage,
                    "decision": "uncertain",
                    "confidence": 0.0,
                    "reasoning": policy_reasoning,
                    "criteria_hits": [],
                    "model_used": "content-filter",
                    "llm_provider": screener._config.provider,  # type: ignore[union-attr]
                    "screened_at": now,
                    "prompt_version": PROMPT_VERSION,
                },
            )
            decisions.append((error.article_id, "uncertain", 0.0))

        failed_written = 0
        for error in real_errors:
            if await write_tombstone(
                error.article_id,
                run.project_id,
                run.criteria_id,
                _exc_str(error.cause),
                db,
                screening_run_id=run.id,
                stage=run.stage,
            ):
                failed_written += 1
            failures.append((error.article_id, type(error.cause).__name__))

        # Count only rows this chunk inserted: a concurrent chunk or an earlier pass may have
        # screened some of these articles already.
        processed_after = await _add_progress(
            db, run.id, done=written + failed_written, failed=failed_written
        )
        _publish_progress(run, processed_after, decisions, failures)

        # Mark run completed if no articles remain unscreened; otherwise send the next chunk.
        await _maybe_complete_run(run.id, run.project_id, run.criteria_id, run.stage, db)
        await _dispatch_next_chunk(db, run.id)


async def _pause_for_daily_limit(db: AsyncSession, run, quota) -> None:
    """The AI's daily limit is reached: keep every stored result, stop, continue at resume_at."""
    from services import notifications
    from services import quota as quota_service

    await db.refresh(run)
    if run.status in ("cancelled", "completed", "failed"):
        return
    run.status = "paused"
    run.paused_reason = quota_service.DAILY_LIMIT
    run.resume_at = quota.resume_at
    await db.commit()
    stage = "full-text" if run.stage == "fulltext" else "abstract"
    await quota_service.notify_paused(
        db,
        run_id=run.id,
        user_ids=await notifications.project_recipients(db, run.project_id),
        project_id=run.project_id,
        link=f"/projects/{run.project_id}/screening",
        resume_at=quota.resume_at,
        what=f"{stage} screening",
    )


async def _dispatch_next_chunk(db: AsyncSession, run_id: str) -> bool:
    """Dispatch the next unscreened chunk of a run that is still running. True if one was sent.

    Called when a chunk has finished (and its progress is committed). Idempotent in effect: a
    chunk that finds its articles already screened does nothing and chains on.
    """
    from db.models import ScreeningRun
    from services.screening import get_fulltext_eligible_articles, get_unscreened_articles

    db.expire_all()
    run = await db.get(ScreeningRun, run_id)
    if run is None or run.status != "running":
        return False
    if run.stage == "fulltext":
        unscreened = await get_fulltext_eligible_articles(
            run.project_id, db, criteria_id=run.criteria_id
        )
    else:
        unscreened = await get_unscreened_articles(run.project_id, run.criteria_id, db)
    if not unscreened:
        return False
    chunk_size = run.chunk_size or 50
    screen_chunk.delay(run_id, [a.id for a in unscreened[:chunk_size]])
    return True


# Wait before the automatic second pass: overload spells usually pass within a couple of minutes.
AUTO_RETRY_DELAY_SECONDS = 120


def _is_transient_tombstone(result) -> bool:
    from litprism.screen.llm import is_transient

    return is_transient(RuntimeError(result.reasoning or ""))


async def _schedule_auto_retry(db: AsyncSession, run_id: str) -> bool:
    """If the run ends with transient error tombstones and has not had its automatic pass yet,
    schedule it and return True (the run then stays `running`)."""
    from db.models import ScreeningResult, ScreeningRun
    from sqlalchemy import select, update

    run = await db.get(ScreeningRun, run_id)
    if run is None or run.status != "running" or run.auto_retry_done:
        return False
    tombstones = (
        await db.scalars(
            select(ScreeningResult)
            .where(ScreeningResult.screening_run_id == run_id)
            .where(ScreeningResult.decision == "error")
        )
    ).all()
    if not any(_is_transient_tombstone(t) for t in tombstones):
        return False
    # Atomic: of several chunks finishing together, only one schedules the pass.
    flipped = await db.execute(
        update(ScreeningRun)
        .where(ScreeningRun.id == run_id, ScreeningRun.auto_retry_done.is_(False))
        .values(auto_retry_done=True)
    )
    await db.commit()
    if flipped.rowcount != 1:
        return True  # another chunk scheduled it
    auto_retry_failed.apply_async(args=[run_id], countdown=AUTO_RETRY_DELAY_SECONDS)
    return True


@celery_app.task
def auto_retry_failed(screening_run_id: str) -> None:
    run_async(_run_auto_retry(screening_run_id))


async def _run_auto_retry(screening_run_id: str) -> None:
    """The automatic second pass, in the same run: delete the run's transient error tombstones,
    take them off its counters and screen those articles again. No new run row."""
    from db.engine import AsyncSessionLocal
    from db.models import ScreeningResult, ScreeningRun
    from sqlalchemy import select

    async with AsyncSessionLocal() as db:
        run = await db.get(ScreeningRun, screening_run_id)
        if run is None or run.status != "running":
            return  # cancelled or paused while waiting: leave the failures for Retry failed
        tombstones = (
            await db.scalars(
                select(ScreeningResult)
                .where(ScreeningResult.project_id == run.project_id)
                .where(ScreeningResult.criteria_id == run.criteria_id)
                .where(ScreeningResult.stage == run.stage)
                .where(ScreeningResult.decision == "error")
            )
        ).all()
        transient = [t for t in tombstones if _is_transient_tombstone(t)]
        mine = sum(1 for t in transient if t.screening_run_id == run.id)
        for t in transient:
            await db.delete(t)
        run.error_count = max((run.error_count or 0) - mine, 0)
        run.screened_count = max((run.screened_count or 0) - mine, 0)
        await db.commit()
    screen_coordinator.delay(screening_run_id)


async def _add_progress(db: AsyncSession, run_id: str, *, done: int, failed: int) -> int:
    """Add to the run's counters in SQL, commit, and return the run's new screened_count.

    Chunks run concurrently and each loaded the run long before it finishes. Writing back
    `loaded value + n` would drop whatever the other chunks added meanwhile. The returned value
    is this chunk's own share of the total, so concurrent chunks report disjoint ranges.
    """
    from db.models import ScreeningRun
    from sqlalchemy import func, update

    new_count = await db.scalar(
        update(ScreeningRun)
        .where(ScreeningRun.id == run_id)
        .values(
            screened_count=func.coalesce(ScreeningRun.screened_count, 0) + done,
            error_count=func.coalesce(ScreeningRun.error_count, 0) + failed,
        )
        .returning(ScreeningRun.screened_count)
    )
    await db.commit()
    return new_count or 0


def _publish_progress(
    run, processed_after: int, decisions: list[tuple[str, str, float]], failures: list
) -> None:
    """Tell the browsers watching this project about a finished chunk (best effort)."""
    from services.events import progress_events, publish_events

    done = len(decisions) + len(failures)
    publish_events(
        run.project_id,
        progress_events(
            processed_before=processed_after - done,
            total=run.total_articles or 0,
            decisions=decisions,
            errors=failures,
        ),
    )


async def _assign_spotcheck(db: AsyncSession, run) -> None:
    """Pick the random sample of this run's model excludes for the human spot-check.

    Idempotent (a re-dispatched task never re-draws) and never raises: the run is already
    completed, and a missing sample can be spotted from the summary.
    """
    run_id = run.id
    try:
        from db.models import ScreeningResult, ScreeningRun
        from services.spotcheck import select_sample
        from sqlalchemy import func, select

        run = await db.get(ScreeningRun, run_id)
        if run.stage != "abstract" or not run.spotcheck_rate:
            return
        already = await db.scalar(
            select(func.count()).where(
                ScreeningResult.screening_run_id == run_id, ScreeningResult.spotcheck.is_(True)
            )
        )
        if already:
            return
        rows = (
            await db.scalars(
                select(ScreeningResult)
                .where(ScreeningResult.screening_run_id == run_id)
                .where(ScreeningResult.decision == "exclude")
                .where(ScreeningResult.human_override.is_(False))
            )
        ).all()
        by_article = {r.article_id: r for r in rows}
        for article_id in select_sample(
            run_id, list(by_article), run.spotcheck_rate, run.spotcheck_min
        ):
            by_article[article_id].spotcheck = True
        await db.commit()
    except Exception:  # noqa: BLE001
        logger.warning("Could not pick the spot-check sample of run %s", run_id, exc_info=True)


async def _record_finished(db: AsyncSession, run) -> None:
    """Write the run's completed (or failed) event to the activity log. Never raises."""
    run_id = run.id
    try:
        from db.models import ActivityEvent, ScreeningRun
        from services import activity
        from sqlalchemy import select

        await db.refresh(run)
        run = await db.get(ScreeningRun, run_id)
        # Idempotent: concurrent chunks and re-dispatched tasks both reach this point.
        existing = await db.scalar(
            select(ActivityEvent.id)
            .where(
                ActivityEvent.project_id == run.project_id,
                ActivityEvent.kind.in_([activity.SCREENING_COMPLETED, activity.SCREENING_FAILED]),
                ActivityEvent.detail["run_id"].as_string() == run_id,
            )
            .limit(1)
        )
        if existing is not None:
            return
        total = run.screened_count or 0
        errors = run.error_count or 0
        stage = "full-text" if run.stage == "fulltext" else "title and abstract"
        if total and errors >= total:
            kind = activity.SCREENING_FAILED
            summary = f"{stage.capitalize()} screening failed: all {total} articles errored."
        else:
            kind = activity.SCREENING_COMPLETED
            summary = f"Finished {stage} screening of {total} articles"
            summary += f" ({errors} could not be screened)." if errors else "."
        await activity.record(
            db,
            run.project_id,
            kind,
            summary,
            detail={"run_id": run.id, "stage": run.stage, "screened": total, "errors": errors},
        )
        await db.commit()
    except Exception:  # noqa: BLE001
        logger.warning("Could not record completion of run %s", run_id, exc_info=True)
        await db.rollback()  # leave the session usable for whatever runs next


async def _notify_finished(db: AsyncSession, run_id: str) -> None:
    """Tell the project owner the run finished (or stopped with errors). Never raises; once
    per run, however many chunks or re-dispatched tasks get here."""
    try:
        from db.models import Project, ScreeningResult, ScreeningRun
        from services import notifications
        from sqlalchemy import func, select

        run = await db.get(ScreeningRun, run_id)
        await db.refresh(run)
        project = await db.get(Project, run.project_id)
        rows = (
            await db.execute(
                select(ScreeningResult.decision, func.count())
                .where(ScreeningResult.screening_run_id == run_id)
                .group_by(ScreeningResult.decision)
            )
        ).all()
        counts = {decision: count for decision, count in rows}
        errors = run.error_count or 0
        stage = "Full-text" if run.stage == "fulltext" else "Abstract"
        name = project.name if project else "your review"
        seconds = None
        if run.completed_at and (run.started_at or run.created_at):
            seconds = (run.completed_at - (run.started_at or run.created_at)).total_seconds()
        link = f"/projects/{run.project_id}/" + (
            "fulltext" if run.stage == "fulltext" else "screening"
        )
        if errors:
            kind = notifications.SCREENING_FAILED
            title = f"Screening stopped: {errors} records need a retry"
        else:
            kind = notifications.BATCH_DONE if run.mode == "batch" else notifications.SCREENING_DONE
            title = f"{stage} screening finished: {name}"
        parts = [
            f"{counts.get(d, 0)} {label}"
            for d, label in (
                ("include", "included"),
                ("exclude", "excluded"),
                ("uncertain", "unsure"),
            )
        ]
        if errors:
            parts.append(f"{errors} errors")
        body = f"{', '.join(parts)}. Took {notifications.took(seconds)}."
        recipients = await notifications.project_recipients(db, run.project_id)
        await notifications.notify(
            db,
            user_ids=recipients,
            project_id=run.project_id,
            kind=kind,
            title=title,
            body=body,
            link=link,
            duration_seconds=seconds,
            dedupe_id=run_id,
        )
    except Exception:  # noqa: BLE001
        logger.warning("Could not notify about run %s", run_id, exc_info=True)
        await db.rollback()


async def _publish_complete(db: AsyncSession, run) -> None:
    """Announce a finished run with its decision counts. Never fails the task: the run is
    already marked completed, and a retry would only repeat the work."""
    try:
        from db.models import ScreeningResult
        from services.events import complete_event, publish_events
        from sqlalchemy import func, select

        # _add_progress updated the counters in SQL, so this object's copy is expired; reading
        # it lazily would fail in an async session. Load it explicitly.
        await db.refresh(run)
        rows = (
            await db.execute(
                select(ScreeningResult.decision, func.count())
                .where(ScreeningResult.screening_run_id == run.id)
                .group_by(ScreeningResult.decision)
            )
        ).all()
        counts = {decision: count for decision, count in rows}
        publish_events(
            run.project_id,
            [complete_event(total_processed=run.screened_count or 0, counts=counts)],
        )
    except Exception:  # noqa: BLE001
        logger.warning("Could not announce completion of run %s", run.id, exc_info=True)


async def _maybe_complete_run(
    run_id: str,
    project_id: str,
    criteria_id: str,
    stage: str,
    db: AsyncSession,
) -> None:
    """Mark the run completed if no unscreened articles remain."""
    from datetime import UTC, datetime

    from db.models import ScreeningRun
    from services.screening import get_fulltext_eligible_articles, get_unscreened_articles
    from sqlalchemy import update

    if stage == "fulltext":
        remaining = await get_fulltext_eligible_articles(project_id, db, criteria_id=criteria_id)
    else:
        remaining = await get_unscreened_articles(project_id, criteria_id, db)

    if remaining:
        return

    if await _schedule_auto_retry(db, run_id):
        return  # not finished: the automatic second pass runs first

    # Atomic transition: of several chunks finishing together, only one flips running → completed.
    flipped = await db.execute(
        update(ScreeningRun)
        .where(ScreeningRun.id == run_id, ScreeningRun.status == "running")
        .values(status="completed", completed_at=datetime.now(UTC))
    )
    await db.commit()
    db.expire_all()
    run = await db.get(ScreeningRun, run_id)
    if run and flipped.rowcount == 1:
        await _assign_spotcheck(db, run)
        # Tell the browser first: the activity log is secondary and must never hold it back.
        await _publish_complete(db, run)
        await _record_finished(db, run)
        await _notify_finished(db, run_id)


# ~15k tokens; keeps a single paper from blowing the model's context window.
_FULLTEXT_MAX_CHARS = 60_000


def _prepare_fulltext_articles(
    articles: list,
) -> tuple[list, list]:
    """
    Split articles into (screenable, no_fulltext).
    Screenable articles are wrapped so their abstract == fulltext_text, truncated to
    _FULLTEXT_MAX_CHARS.
    """
    from dataclasses import dataclass

    @dataclass
    class _FulltextAdapter:
        id: str
        title: str
        abstract: str | None

    screenable = []
    no_fulltext = []
    for a in articles:
        if a.fulltext_text:
            text = a.fulltext_text[:_FULLTEXT_MAX_CHARS]
            screenable.append(_FulltextAdapter(id=a.id, title=a.title, abstract=text))
        else:
            no_fulltext.append(a)
    return screenable, no_fulltext


async def _write_chunk_tombstones(
    screening_run_id: str, article_ids: list[str], cause: str
) -> None:
    """
    Writes tombstones for all unscreened articles in a chunk after max retries are exceeded.
    Skips articles that already have a result (idempotent).
    """
    from db.engine import AsyncSessionLocal
    from db.models import ScreeningResult, ScreeningRun
    from services.screening import write_tombstone
    from sqlalchemy import select

    async with AsyncSessionLocal() as db:
        run = await db.get(ScreeningRun, screening_run_id)
        if not run:
            return

        already = set(
            (
                await db.scalars(
                    select(ScreeningResult.article_id)
                    .where(ScreeningResult.article_id.in_(article_ids))
                    .where(ScreeningResult.criteria_id == run.criteria_id)
                    .where(ScreeningResult.stage == run.stage)
                )
            ).all()
        )
        remaining_ids = [aid for aid in article_ids if aid not in already]

        written = 0
        for article_id in remaining_ids:
            written += await write_tombstone(
                article_id,
                run.project_id,
                run.criteria_id,
                cause,
                db,
                screening_run_id=run.id,
                stage=run.stage,
            )

        processed_after = await _add_progress(db, run.id, done=written, failed=written)
        _publish_progress(run, processed_after, [], [(aid, "ChunkFailed") for aid in remaining_ids])
        await _maybe_complete_run(run.id, run.project_id, run.criteria_id, run.stage, db)
        await _dispatch_next_chunk(db, run.id)

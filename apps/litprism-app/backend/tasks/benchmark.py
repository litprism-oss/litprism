from tasks._async import run_async
from tasks.celery_app import celery_app


@celery_app.task
def run_benchmark(run_id: str) -> None:
    run_async(_run(run_id))


async def _run(run_id: str) -> None:
    import time
    from datetime import UTC, datetime

    from db.engine import AsyncSessionLocal
    from db.models import BenchmarkDataset, BenchmarkRecord, BenchmarkRun
    from litprism.screen.criteria import Criteria
    from litprism.screen.llm import DailyQuotaExceeded, Usage, usage_sink
    from litprism.screen.models import ScreeningResult
    from litprism.screen.screener import Screener
    from litprism.screen.strategies import StrategyConfig, get_strategy
    from services.benchmarks import CHUNK, as_article, score
    from sqlalchemy import select

    ds = None
    async with AsyncSessionLocal() as db:
        run = await db.get(BenchmarkRun, run_id)
        if run is None or run.status not in ("pending", "running"):
            return
        try:
            ds = await db.get(BenchmarkDataset, run.dataset_id)
            records = list(
                (
                    await db.execute(
                        select(BenchmarkRecord).where(BenchmarkRecord.dataset_id == ds.id)
                    )
                ).scalars()
            )
            screener = Screener.from_env()
            screener.use_model(run.model)
            strategy = get_strategy(run.strategy)
            labels = {r.id: r.label for r in records}
            config = StrategyConfig(
                screener,
                labels=labels,
                pool=[as_article(r) for r in records],
                escalation_model=run.escalation_model,
            )
            usage, started = Usage(), time.monotonic()
            token = usage_sink.set(usage)
            criteria = Criteria(
                inclusion=ds.criteria["inclusion"], exclusion=ds.criteria["exclusion"]
            )
            results, error_count, held_out, start = [], 0, set(), 0
            prior_calls, prior_seconds = 0, 0.0
            if run.partial:  # continuing after a pause at the daily limit: keep what was done
                results = [ScreeningResult.model_validate(d) for d in run.partial["results"]]
                error_count = run.partial.get("errors", 0)
                held_out = set(run.partial.get("held_out", []))
                start = run.partial.get("next", 0)
                prior_calls = run.partial.get("calls", 0)
                prior_seconds = run.partial.get("seconds", 0.0)
                run.partial = None
            run.status, run.total, run.processed = "running", len(records), start
            run.progress_at = last_progress = datetime.now(UTC)
            run.paused_reason, run.resume_at = None, None
            await db.commit()

            try:
                for i in range(start, len(records), CHUNK):
                    chunk = records[i : i + CHUNK]
                    try:
                        out = await strategy.screen(
                            [as_article(r) for r in chunk], criteria, config=config
                        )
                    except DailyQuotaExceeded as quota:
                        await _pause(
                            db,
                            run,
                            ds,
                            quota,
                            (results, error_count, held_out, i),
                            {
                                "calls": prior_calls + screener.calls,
                                "seconds": prior_seconds + time.monotonic() - started,
                            },
                        )
                        return
                    results.extend(out.results)
                    error_count += len(out.errors)
                    held_out |= out.excluded_ids
                    run.processed = min(i + CHUNK, len(records))
                    now = datetime.now(UTC)
                    if (now - last_progress).total_seconds() >= PROGRESS_WRITE_EVERY:
                        run.progress_at = last_progress = now
                    await db.commit()
                    await db.refresh(run)
                    if run.status != "running":  # expired, failed or cancelled meanwhile: stop
                        return
            finally:
                usage_sink.reset(token)
            run.calls = prior_calls + screener.calls
            run.duration_seconds = round(prior_seconds + time.monotonic() - started, 1)
            if usage.reported:
                run.input_tokens, run.output_tokens = usage.input_tokens, usage.output_tokens
            run.excluded_from_scoring = len(held_out)
            if run.escalation_model:
                run.escalated = sum(1 for r in results if r.escalated)

            if results:
                run.model_used = results[0].model_used.split(" → ")[0]  # the first model
            run.metrics = score(
                results,
                {r.id: r.label for r in records},
                error_count,
                {r.id: r.title for r in records},
            )
            run.status = "completed"
        except Exception as exc:  # noqa: BLE001 - surface any failure on the run
            run.status = "failed"
            run.error = (str(exc) or repr(exc))[:500]
        run.completed_at = datetime.now(UTC)
        await db.commit()
        await _notify_done(db, run, ds)


PROGRESS_WRITE_EVERY = 10  # seconds between `progress_at` writes


async def _pause(db, run, ds, quota, progress, totals) -> None:
    """The AI's daily limit is reached: keep the records scored so far and continue later."""
    from services import quota as quota_service

    results, error_count, held_out, next_index = progress
    await db.refresh(run)
    if run.status != "running":
        return
    run.status = "paused"
    run.paused_reason = quota_service.DAILY_LIMIT
    run.resume_at = quota.resume_at
    run.partial = {
        "results": [r.model_dump(mode="json") for r in results],
        "errors": error_count,
        "held_out": sorted(held_out),
        "next": next_index,
        **totals,
    }
    run.processed = next_index
    await db.commit()
    if run.owner_id:
        await quota_service.notify_paused(
            db,
            run_id=run.id,
            user_ids=[run.owner_id],
            project_id=None,
            link="/benchmarks",
            resume_at=quota.resume_at,
            what=f"benchmark {ds.name if ds else ''} · {run.strategy}".strip(),
        )


async def _notify_done(db, run, ds) -> None:
    from services import notifications

    if not run.owner_id:
        return
    name = ds.name if ds else "Benchmark"
    if run.status == "completed":
        title = f"Benchmark finished: {name} · {run.strategy}"
        recall = (run.metrics or {}).get("recall")
        body = f"Recall {recall:.0%}. " if isinstance(recall, int | float) else ""
        body += f"Took {notifications.took(run.duration_seconds)}."
    else:
        title = f"Benchmark failed: {name} · {run.strategy}"
        body = run.error or "The run stopped with an error."
    await notifications.notify(
        db,
        user_ids=[run.owner_id],
        project_id=None,
        kind=notifications.BENCHMARK_DONE,
        title=title,
        body=body,
        link="/benchmarks",
        duration_seconds=run.duration_seconds,
        dedupe_id=run.id,
    )

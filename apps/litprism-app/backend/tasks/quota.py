"""Continue runs that were paused at the AI's daily limit."""

from tasks._async import run_async
from tasks.celery_app import celery_app


@celery_app.task
def resume_paused() -> None:
    run_async(resume_due_runs())


async def resume_due_runs() -> int:
    """Set every daily-limit pause whose time has come back to running and re-dispatch it."""
    from datetime import UTC, datetime

    from db.engine import AsyncSessionLocal
    from db.models import BenchmarkRun, ScreeningRun
    from services.quota import DAILY_LIMIT
    from sqlalchemy import select

    now = datetime.now(UTC)
    resumed = 0
    async with AsyncSessionLocal() as db:
        screening = (
            await db.scalars(
                select(ScreeningRun).where(
                    ScreeningRun.status == "paused",
                    ScreeningRun.paused_reason == DAILY_LIMIT,
                    ScreeningRun.resume_at <= now,
                )
            )
        ).all()
        benchmarks = (
            await db.scalars(
                select(BenchmarkRun).where(
                    BenchmarkRun.status == "paused",
                    BenchmarkRun.paused_reason == DAILY_LIMIT,
                    BenchmarkRun.resume_at <= now,
                )
            )
        ).all()
        for run in screening:
            resume_screening(run)
        for brun in benchmarks:
            brun.status, brun.paused_reason, brun.resume_at = "pending", None, None
            brun.progress_at = datetime.now(UTC)
        await db.commit()
        ids = [r.id for r in screening], [b.id for b in benchmarks]
    from tasks.benchmark import run_benchmark
    from tasks.screening import screen_coordinator

    for run_id in ids[0]:
        screen_coordinator.delay(run_id)
        resumed += 1
    for run_id in ids[1]:
        run_benchmark.delay(run_id)
        resumed += 1
    return resumed


def resume_screening(run) -> None:
    """Un-pause a screening run (the caller commits and dispatches)."""
    from datetime import UTC, datetime

    run.status = "running"
    run.paused_reason = None
    run.resume_at = None
    run.resumed_at = datetime.now(UTC)

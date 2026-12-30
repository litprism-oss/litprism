import logging

from tasks._async import run_async
from tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, max_retries=2)
def retrieve_fulltext_task(self, project_id: str) -> dict:
    """Background task to retrieve full text for full-text candidates in a project."""
    from db.engine import AsyncSessionLocal
    from services.fulltext import retrieve_fulltext_for_project

    async def _run():
        import time

        started = time.monotonic()
        async with AsyncSessionLocal() as db:
            counts = await retrieve_fulltext_for_project(project_id, db)
            await _notify_done(db, project_id, counts, time.monotonic() - started, self.request.id)
            return counts

    try:
        result = run_async(_run())
        logger.info("Full text retrieval task complete: %s", result)
        return result
    except Exception as exc:
        logger.error("Full text retrieval task failed: %s", exc)
        raise self.retry(exc=exc, countdown=120) from exc


async def _notify_done(db, project_id: str, counts: dict, seconds: float, task_id: str | None):
    """Tell the project owner the retrieval finished. Nothing to say if nothing was tried."""
    from uuid import uuid4

    from db.models import Project
    from services import notifications

    found = counts.get("retrieved", 0)
    tried = found + counts.get("unavailable", 0) + counts.get("errors", 0)
    if not tried:
        return
    project = await db.get(Project, project_id)
    recipients = await notifications.project_recipients(db, project_id)
    await notifications.notify(
        db,
        user_ids=recipients,
        project_id=project_id,
        kind=notifications.FULLTEXT_DONE,
        title=f"Full texts fetched: {found} of {tried} found",
        body=(
            f"{project.name if project else 'Your review'}: {found} found, "
            f"{counts.get('unavailable', 0)} not available, {counts.get('errors', 0)} errors. "
            f"Took {notifications.took(seconds)}."
        ),
        link=f"/projects/{project_id}/fulltext",
        duration_seconds=seconds,
        dedupe_id=task_id or str(uuid4()),
    )

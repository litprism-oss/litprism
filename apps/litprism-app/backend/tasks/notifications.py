from tasks._async import run_async
from tasks.celery_app import celery_app


@celery_app.task(bind=True, max_retries=3)
def send_email(self, notification_id: str) -> None:
    """Email one notification. Runs in a worker so a slow provider never blocks screening."""
    from db.engine import AsyncSessionLocal
    from services.notifications import deliver

    async def _run() -> None:
        async with AsyncSessionLocal() as db:
            await deliver(db, notification_id)

    try:
        run_async(_run())
    except Exception as exc:
        raise self.retry(exc=exc, countdown=30 * 2**self.request.retries) from exc

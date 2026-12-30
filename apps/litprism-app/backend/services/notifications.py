"""Tell people when a long task finishes: an in-app row, and an email if they want one.

`notify` never raises: a notice is secondary to the task that produced it.
"""

import html
import logging
from datetime import UTC, datetime

import httpx
from config import settings
from db.models import Notification, Project, User
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

SCREENING_DONE = "screening_done"
SCREENING_FAILED = "screening_failed"
FULLTEXT_DONE = "fulltext_done"
BENCHMARK_DONE = "benchmark_done"
BATCH_DONE = "batch_done"
PAUSED_DAILY_LIMIT = "paused_daily_limit"

RESEND_URL = "https://api.resend.com/emails"
LONG_TASK_SECONDS = 300  # "long" email mode: only tasks that took over 5 minutes
EMAIL_MODES = ("long", "all", "off")


def email_configured() -> bool:
    return bool(settings.resend_api_key.strip() and settings.email_from.strip())


def wants_email(user: User, *, kind: str, duration_seconds: float | None) -> bool:
    mode = user.email_notifications or "long"
    if mode == "off" or not (user.notify_email or user.email):
        return False
    if mode == "all" or kind == BATCH_DONE:
        return True
    return (duration_seconds or 0) > LONG_TASK_SECONDS


def took(seconds: float | None) -> str:
    """'4 min', '1 h 5 min' — plain words for how long a task ran."""
    if not seconds or seconds < 60:
        return "under a minute"
    minutes = round(seconds / 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes} min" if hours else f"{minutes} min"


async def project_recipients(db: AsyncSession, project_id: str, *extra: str | None) -> list[str]:
    """The project owner plus whoever started the task, once each, only users that exist."""
    owner = await db.scalar(select(Project.owner_id).where(Project.id == project_id))
    ids = list(dict.fromkeys(i for i in (owner, *extra) if i))
    if not ids:
        return []
    found = (await db.execute(select(User.id).where(User.id.in_(ids)))).scalars().all()
    return [i for i in ids if i in set(found)]


async def notify(
    db: AsyncSession,
    *,
    user_ids: list[str],
    project_id: str | None,
    kind: str,
    title: str,
    body: str,
    link: str,
    duration_seconds: float | None = None,
    dedupe_id: str,
) -> list[str]:
    """Create one notification per user (once per `kind` + `dedupe_id`) and queue the email.

    Returns the ids of the rows created now.
    """
    created: list[str] = []
    try:
        key = f"{kind}:{dedupe_id}"
        for user_id in dict.fromkeys(user_ids):
            user = await db.get(User, user_id)
            if user is None:
                continue
            exists = await db.scalar(
                select(Notification.id).where(
                    Notification.user_id == user_id, Notification.dedupe_key == key
                )
            )
            if exists:
                continue
            row = Notification(
                user_id=user_id,
                project_id=project_id,
                kind=kind,
                title=title,
                body=body,
                link=link,
                dedupe_key=key,
            )
            db.add(row)
            try:
                await db.commit()
            except IntegrityError:  # another worker created it first
                await db.rollback()
                continue
            created.append(row.id)
            if email_configured() and wants_email(
                user, kind=kind, duration_seconds=duration_seconds
            ):
                _queue_email(row.id)
    except Exception:  # noqa: BLE001
        logger.warning("Could not create notifications for %s", dedupe_id, exc_info=True)
        await db.rollback()
    return created


def _queue_email(notification_id: str) -> None:
    try:
        from tasks.notifications import send_email

        send_email.delay(notification_id)
    except Exception:  # noqa: BLE001 - e.g. the broker is down; the in-app notice still exists
        logger.warning("Could not queue the email for %s", notification_id, exc_info=True)


def render_email(title: str, body: str, link: str) -> tuple[str, str]:
    """(plain text, html) for a task-finished email."""
    url = settings.app_url.rstrip("/") + link
    footer = "You get this because you started this task. Change it in Settings → Notifications."
    text = f"{title}\n\n{body}\n\nOpen in LitPrism: {url}\n\n{footer}\n"
    page = (
        '<div style="font-family:system-ui,sans-serif;max-width:520px;margin:0 auto;color:#111">'
        f'<h2 style="margin:0 0 12px">{html.escape(title)}</h2>'
        f'<p style="margin:0 0 20px;white-space:pre-line">{html.escape(body)}</p>'
        f'<a href="{html.escape(url, quote=True)}" style="display:inline-block;padding:10px 18px;'
        'background:#111;color:#fff;border-radius:6px;text-decoration:none">Open in LitPrism</a>'
        f'<p style="margin:28px 0 0;font-size:12px;color:#666">{html.escape(footer)}</p></div>'
    )
    return text, page


async def send_email_message(to: str, subject: str, text: str, page: str) -> None:
    """POST to Resend. Raises on any failure so the Celery task can retry."""
    async with httpx.AsyncClient(timeout=20.0) as http:
        resp = await http.post(
            RESEND_URL,
            headers={"Authorization": f"Bearer {settings.resend_api_key}"},
            json={
                "from": settings.email_from,
                "to": [to],
                "subject": subject,
                "text": text,
                "html": page,
            },
        )
        resp.raise_for_status()


async def deliver(db: AsyncSession, notification_id: str) -> bool:
    """Send the email for one notification, once. Returns True if it was sent now."""
    row = await db.get(Notification, notification_id)
    if row is None or row.emailed_at is not None or not email_configured():
        return False
    user = await db.get(User, row.user_id)
    to = (user.notify_email or user.email) if user else None
    if not to:
        return False
    text, page = render_email(row.title, row.body, row.link)
    await send_email_message(to, row.title, text, page)
    row.emailed_at = datetime.now(UTC)
    await db.commit()
    return True

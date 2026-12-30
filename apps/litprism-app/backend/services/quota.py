"""The AI provider's daily request limit: counting calls, pausing runs, telling people.

A run that hits the limit is paused (status "paused", paused_reason "daily_limit") with every
stored result kept; the beat task `tasks.quota.resume_paused` continues it at `resume_at`.
"""

import logging
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from config import settings

logger = logging.getLogger(__name__)

DAILY_LIMIT = "daily_limit"
_PACIFIC = ZoneInfo("America/Los_Angeles")
_COUNTER_TTL_SECONDS = 2 * 24 * 3600


def pacific_day(now: datetime | None = None) -> str:
    """The provider's quota day (it resets at midnight Pacific time)."""
    return (now or datetime.now(UTC)).astimezone(_PACIFIC).strftime("%Y-%m-%d")


def counter_key(model: str, now: datetime | None = None) -> str:
    return f"llm_calls:{model}:{pacific_day(now)}"


def _redis():
    import redis as redis_lib

    return redis_lib.from_url(
        settings.celery_broker_url, socket_connect_timeout=1, socket_timeout=1
    )


def count_call(model: str) -> None:
    """Add one to today's counter for the model. Never raises."""
    try:
        r = _redis()
        key = counter_key(model)
        r.incr(key)
        r.expire(key, _COUNTER_TTL_SECONDS)
    except Exception:  # noqa: BLE001 - counting is best effort
        logger.debug("Could not count an LLM call", exc_info=True)


def install_call_counter() -> None:
    """Make the screening package count every provider call (called when a worker starts)."""
    from litprism.screen import llm

    llm.call_observer = count_call


def calls_used(model: str | None = None) -> int | None:
    """Calls counted today for the model (default: the configured one); None if unknown."""
    name = model or settings.llm_model
    candidates = {name, f"{settings.llm_provider}/{name}", f"gemini/{name}"}
    try:
        r = _redis()
        total = 0
        for candidate in candidates:
            value = r.get(counter_key(candidate))
            total += int(value) if value else 0
        return total
    except Exception:  # noqa: BLE001
        return None


def daily_calls(model: str | None = None) -> tuple[int | None, int | None]:
    """(calls used today, calls left today). Left is None unless LLM_DAILY_LIMIT is set."""
    used = calls_used(model)
    limit = settings.llm_daily_limit
    if limit and limit > 0 and used is not None:
        return used, max(limit - used, 0)
    return used, None


def local_clock(when: datetime) -> str:
    """'09:00' in the configured time zone."""
    try:
        zone = ZoneInfo(settings.quota_timezone)
    except Exception:  # noqa: BLE001
        zone = ZoneInfo("Europe/Zurich")
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return when.astimezone(zone).strftime("%H:%M")


def paused_message(resume_at: datetime) -> str:
    return (
        "Paused: the AI's daily free limit is reached. "
        f"LitPrism continues by itself at {local_clock(resume_at)}."
    )


async def notify_paused(db, *, run_id: str, user_ids: list[str], project_id, link, resume_at, what):
    """One "paused" notice per run per quota day (a re-pause the same day stays quiet)."""
    from services import notifications

    if not user_ids:
        return
    await notifications.notify(
        db,
        user_ids=user_ids,
        project_id=project_id,
        kind=notifications.PAUSED_DAILY_LIMIT,
        title=f"Paused: {what}",
        body=paused_message(resume_at),
        link=link,
        dedupe_id=f"{run_id}:{pacific_day()}",
    )

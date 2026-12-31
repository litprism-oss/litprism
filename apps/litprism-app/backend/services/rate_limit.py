"""One shared requests-per-minute budget per AI model, across every worker process.

Reviews, benchmarks, the automatic second pass and escalation calls all wait on the same Redis
sliding window (key `llm_rpm:<model>`), so together they stay under the provider's limit.
If Redis cannot be reached the limiter falls back to the in-process one (logged once).
"""

import asyncio
import logging
import random
import uuid

from config import settings
from litprism.screen import llm

logger = logging.getLogger(__name__)

KEY_PREFIX = "llm_rpm:"
_WINDOW_MS = 60_000

# Atomic: drop calls older than the window; take a slot (return 0) or return the milliseconds
# until the oldest call leaves the window. Uses Redis' own clock, so workers need no clock sync.
_SCRIPT = """
local t = redis.call('TIME')
local now = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
local window = tonumber(ARGV[2])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)
if redis.call('ZCARD', KEYS[1]) < tonumber(ARGV[1]) then
  redis.call('ZADD', KEYS[1], now, ARGV[3])
  redis.call('PEXPIRE', KEYS[1], window * 2)
  return 0
end
local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
return math.max(tonumber(oldest[2]) + window - now, 1)
"""


def window_key(model: str) -> str:
    return f"{KEY_PREFIX}{llm._model_key(model)}"


class RedisLimiter:
    """Sliding window per model in Redis; never busy-loops (sleeps until the next slot)."""

    def __init__(self, client=None, fallback: llm.InProcessLimiter | None = None, sleep=None):
        self._client = client
        self._fallback = fallback or llm.InProcessLimiter()
        self._sleep = sleep or asyncio.sleep
        self._warned = False

    def _redis(self):
        if self._client is None:
            import redis.asyncio as redis_async

            self._client = redis_async.from_url(
                settings.celery_broker_url, socket_connect_timeout=1, socket_timeout=2
            )
        return self._client

    async def acquire(self, model: str) -> None:
        rpm = llm.rpm_for(model)
        if rpm is None:
            return
        key = window_key(model)
        while True:
            try:
                wait_ms = int(
                    await self._redis().eval(_SCRIPT, 1, key, rpm, _WINDOW_MS, uuid.uuid4().hex)
                )
            except Exception:  # noqa: BLE001 - pacing must never take a run down
                if not self._warned:
                    self._warned = True
                    logger.warning("Redis rate limiter unavailable; pacing in this process only")
                await self._fallback.acquire(model)
                return
            if wait_ms <= 0:
                return
            await self._sleep(wait_ms / 1000 + random.uniform(0.0, 0.25))


def install_rate_limiter() -> None:
    """Pace every AI call through the shared Redis window (worker start and API start)."""
    llm.set_rate_limiter(RedisLimiter())


def rpm_for_model(model: str | None) -> int | None:
    """The model's requests-per-minute limit as configured; None = unpaced."""
    if not model:
        return None
    return llm.rpm_for(model if "/" in model else f"{_provider_prefix()}{model}")


def expected_minutes(calls: int, model: str | None) -> float | None:
    """Minutes `calls` AI calls take at the model's requests-per-minute limit; None if unpaced."""
    rpm = rpm_for_model(model)
    if calls <= 0 or rpm is None:
        return None
    return round(calls / rpm, 1)


def _provider_prefix() -> str:
    return {"gemini": "gemini/", "azure": "azure/", "ollama": "ollama/"}.get(
        settings.llm_provider, ""
    )

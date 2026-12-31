"""Pacing across workers: one shared per-model window, run-start estimates, Redis fallback."""

from unittest.mock import patch

from litprism.screen import llm
from services import rate_limit
from services.benchmarks import seed_datasets
from services.rate_limit import RedisLimiter, expected_minutes, window_key


class FakeRedis:
    """Emulates the sliding-window script on shared state, with a controllable clock (ms)."""

    def __init__(self) -> None:
        self.now_ms = 1_000_000
        self.windows: dict[str, list[int]] = {}

    async def eval(self, _script, _numkeys, key, rpm, window_ms, _member):
        calls = [t for t in self.windows.get(key, []) if t > self.now_ms - window_ms]
        if len(calls) < rpm:
            calls.append(self.now_ms)
            self.windows[key] = calls
            return 0
        self.windows[key] = calls
        return max(min(calls) + window_ms - self.now_ms, 1)


def _sleeper(redis: FakeRedis, log: list[float]):
    async def sleep(seconds: float) -> None:
        log.append(seconds)
        redis.now_ms += int(seconds * 1000)

    return sleep


async def test_two_workers_share_one_window(monkeypatch):
    monkeypatch.setenv("LLM_RPM", "10")
    monkeypatch.setattr(rate_limit.random, "uniform", lambda a, b: 0.0)
    redis, waits = FakeRedis(), []
    a = RedisLimiter(client=redis, sleep=_sleeper(redis, waits))
    b = RedisLimiter(client=redis, sleep=_sleeper(redis, waits))
    start = redis.now_ms
    for _ in range(5):
        await a.acquire("gemini/m")
        await b.acquire("gemini/m")
    assert waits == []  # 10 calls fit the window
    await a.acquire("gemini/m")  # the 11th waits for the window to move
    assert redis.now_ms - start >= 60_000
    assert window_key("gemini/m") == "llm_rpm:m"


async def test_models_have_separate_windows(monkeypatch):
    monkeypatch.setenv("LLM_RPM", "1")
    redis, waits = FakeRedis(), []
    limiter = RedisLimiter(client=redis, sleep=_sleeper(redis, waits))
    await limiter.acquire("gemini/a")
    await limiter.acquire("gemini/b")
    assert waits == []


async def test_unpaced_model_never_touches_redis(monkeypatch):
    monkeypatch.delenv("LLM_RPM", raising=False)

    class Boom:
        async def eval(self, *a):
            raise AssertionError("not called")

    await RedisLimiter(client=Boom()).acquire("gpt-4o-mini")


async def test_redis_down_falls_back_to_in_process(monkeypatch, caplog):
    monkeypatch.setenv("LLM_RPM", "10")

    class Down:
        async def eval(self, *a):
            raise ConnectionError("no redis")

    limiter = RedisLimiter(client=Down())
    for _ in range(3):
        await limiter.acquire("gemini/m")  # in-process window, well inside the limit
    assert caplog.text.count("Redis rate limiter unavailable") == 1


def test_install_sets_the_package_limiter():
    try:
        rate_limit.install_rate_limiter()
        assert isinstance(llm._rate_limiter, RedisLimiter)
    finally:
        llm.set_rate_limiter(None)


def test_expected_minutes(monkeypatch):
    monkeypatch.setenv("LLM_RPM", "10")
    with patch.object(rate_limit.settings, "llm_provider", "gemini"):
        assert expected_minutes(110, "gemini-3.5-flash-lite") == 11.0
        assert expected_minutes(0, "gemini-3.5-flash-lite") is None
    monkeypatch.setenv("LLM_RPM", "0")
    assert expected_minutes(110, "gemini-3.5-flash-lite") is None


async def test_benchmark_start_reports_expected_minutes(client, db, monkeypatch):
    monkeypatch.setenv("LLM_RPM", "10")
    await seed_datasets(db)
    slug = (await client.get("/benchmarks")).json()[0]["slug"]
    with (
        patch("api.benchmarks.run_benchmark.delay"),
        patch.object(rate_limit.settings, "llm_provider", "gemini"),
    ):
        body = (await client.post(f"/benchmarks/{slug}/run", json={"model": "gemini-x"})).json()
    assert body["rpm_limit"] == 10
    assert body["expected_minutes"] == round(body["estimated_calls"] / 10, 1)


async def test_ai_quota_reports_the_rpm_limit(client, monkeypatch):
    monkeypatch.setenv("LLM_RPM_LIMITS", '{"gemini-x": 15}')
    with patch.object(rate_limit.settings, "llm_provider", "gemini"):
        body = (await client.get("/me/ai-quota", params={"model": "gemini-x"})).json()
        other = (await client.get("/me/ai-quota", params={"model": "gemini-y"})).json()
    assert body["rpm_limit"] == 15
    assert other["rpm_limit"] is None  # LLM_RPM=0 from the fixture: unpaced

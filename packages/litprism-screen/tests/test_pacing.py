"""Pacing: calls stay under the per-model requests-per-minute limit."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import litellm
import pytest
from litprism.screen import llm
from litprism.screen.llm import (
    GeminiConfig,
    InProcessLimiter,
    OllamaConfig,
    OpenAIConfig,
    _call_with_retry,
    call_budget,
    rpm_for,
    rpm_for_config,
)


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    monkeypatch.setattr(llm, "_jitter_wait", lambda: 0.0)
    return FakeClock()


def _ok():
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="{}"))])


def test_rpm_defaults(monkeypatch):
    monkeypatch.delenv("LLM_RPM", raising=False)
    assert rpm_for("gemini/gemini-3.5-flash-lite") == 10
    assert rpm_for("gemini/gemma-4-31b-it") == 10
    assert rpm_for("gpt-4o-mini") is None
    assert rpm_for("azure/dep") is None
    assert rpm_for("ollama/llama3.2") is None
    assert rpm_for_config(GeminiConfig(api_key="k")) == 10
    assert rpm_for_config(OpenAIConfig(api_key="k")) is None
    assert rpm_for_config(OllamaConfig()) is None


def test_rpm_env_overrides(monkeypatch):
    monkeypatch.setenv("LLM_RPM", "20")
    assert rpm_for("gemini/x") == 20
    assert rpm_for("gpt-4o-mini") == 20
    monkeypatch.setenv("LLM_RPM_LIMITS", '{"gemini-3.5-flash-lite": 15, "gemma-4-31b-it": 0}')
    assert rpm_for("gemini/gemini-3.5-flash-lite") == 15
    assert rpm_for("gemini/gemma-4-31b-it") is None  # 0 = unpaced
    assert rpm_for("gemini/other") == 20  # not listed: falls back to LLM_RPM
    monkeypatch.setenv("LLM_RPM", "0")
    assert rpm_for("gemini/other") is None


def test_rpm_ignores_broken_json(monkeypatch):
    monkeypatch.delenv("LLM_RPM", raising=False)
    monkeypatch.setenv("LLM_RPM_LIMITS", "{nope")
    assert rpm_for("gemini/x") == 10


async def test_25_calls_at_rpm_10_take_two_windows(monkeypatch, clock):
    monkeypatch.setenv("LLM_RPM", "10")
    limiter = InProcessLimiter(clock=clock, sleep=clock.sleep)
    start = clock.now
    for _ in range(25):
        await limiter.acquire("gemini/m")
    assert clock.now - start >= 120.0
    assert clock.now - start < 125.0


async def test_calls_inside_the_limit_do_not_wait(monkeypatch, clock):
    monkeypatch.setenv("LLM_RPM", "10")
    limiter = InProcessLimiter(clock=clock, sleep=clock.sleep)
    for _ in range(10):
        await limiter.acquire("gemini/m")
    assert clock.sleeps == []


async def test_models_do_not_block_each_other(monkeypatch, clock):
    monkeypatch.setenv("LLM_RPM", "2")
    limiter = InProcessLimiter(clock=clock, sleep=clock.sleep)
    for model in ("gemini/a", "gemini/b", "gemini/a", "gemini/b"):
        await limiter.acquire(model)
    assert clock.sleeps == []


async def test_unpaced_models_never_wait(monkeypatch, clock):
    monkeypatch.delenv("LLM_RPM", raising=False)
    limiter = InProcessLimiter(clock=clock, sleep=clock.sleep)
    for _ in range(100):
        await limiter.acquire("gpt-4o-mini")
    assert clock.sleeps == []


async def test_every_attempt_acquires_including_retries(monkeypatch):
    seen: list[str] = []

    class Spy:
        async def acquire(self, model: str) -> None:
            seen.append(model)

    async def no_sleep(_s: float) -> None:
        return None

    err = litellm.RateLimitError(message="429", llm_provider="gemini", model="m")
    mock = AsyncMock(side_effect=[err, err, _ok()])
    llm.set_rate_limiter(Spy())
    try:
        with (
            patch.object(llm.litellm, "acompletion", mock),
            patch.object(llm, "_sleeper", no_sleep),
            patch.object(llm, "_jitter", lambda: 1.0),
        ):
            await _call_with_retry({"model": "gemini/m", "messages": []}, 5.0)
    finally:
        llm.set_rate_limiter(None)
    assert seen == ["gemini/m"] * 3


async def test_a_broken_limiter_does_not_fail_the_call():
    class Broken:
        async def acquire(self, model: str) -> None:
            raise RuntimeError("redis down")

    llm.set_rate_limiter(Broken())
    try:
        with patch.object(llm.litellm, "acompletion", AsyncMock(return_value=_ok())):
            assert await _call_with_retry({"model": "gemini/m", "messages": []}, 5.0) == "{}"
    finally:
        llm.set_rate_limiter(None)


def test_call_budget_allows_for_pacing_waits(monkeypatch):
    monkeypatch.setenv("LLM_RPM", "10")
    paced = call_budget(GeminiConfig(api_key="k"))
    monkeypatch.setenv("LLM_RPM", "0")
    assert paced > call_budget(GeminiConfig(api_key="k"))

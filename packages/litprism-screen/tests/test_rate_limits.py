"""Rate limits: honour the provider's retry hint, lower default concurrency for Gemini."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import litellm
import pytest
from litprism.screen import llm
from litprism.screen.criteria import Criteria
from litprism.screen.exceptions import ScreeningError
from litprism.screen.llm import (
    GeminiConfig,
    OllamaConfig,
    OpenAIConfig,
    _call_with_retry,
    _retry_hint_seconds,
    call_budget,
    default_concurrency,
    is_transient,
)
from litprism.screen.screener import Screener


def _rate_limit(message: str) -> litellm.RateLimitError:
    return litellm.RateLimitError(message=message, llm_provider="gemini", model="m")


def _ok(content: str = "{}"):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


@pytest.fixture
def sleeps():
    """Replace the real sleep; returns the list of waits requested."""
    waits: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        waits.append(seconds)

    with patch.object(llm, "_sleeper", fake_sleep), patch.object(llm, "_jitter", lambda: 1.0):
        yield waits


# --- the hint -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("You exceeded your current quota. Please retry in 36.512345s.", 36.512345),
        ('{"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "36s"}', 36.0),
        ('"retryDelay":"7.5s"', 7.5),
        ("Rate limited, retry in 12 s", 12.0),
        ("RETRY IN 5S", 5.0),
        ("Too many requests", None),
        ("Please retry later", None),
        ("retrying in a bit", None),
        ("", None),
    ],
)
def test_retry_hint_parsing(message, expected):
    hint = _retry_hint_seconds(RuntimeError(message))
    assert hint == pytest.approx(expected) if expected is not None else hint is None


# --- waiting -----------------------------------------------------------------------------


async def test_waits_for_the_providers_hint_not_a_second_or_two(sleeps):
    err = _rate_limit("quota exceeded. Please retry in 30s.")
    with patch.object(llm.litellm, "acompletion", AsyncMock(side_effect=[err, err, _ok("done")])):
        assert await _call_with_retry({}, 60) == "done"
    assert sleeps == [31.0, 31.0]  # hint + 1 s, twice


async def test_a_long_hint_under_ten_minutes_is_capped(sleeps):
    err = _rate_limit("Please retry in 500s")
    with patch.object(llm.litellm, "acompletion", AsyncMock(side_effect=[err, _ok()])):
        await _call_with_retry({}, 60)
    assert sleeps == [llm._MAX_RATE_LIMIT_WAIT]


async def test_a_tiny_hint_still_gets_the_normal_backoff(sleeps):
    err = _rate_limit("Please retry in 0.2s")
    with patch.object(llm.litellm, "acompletion", AsyncMock(side_effect=[err, err, _ok()])):
        await _call_with_retry({}, 60)
    assert sleeps == [2.0, 4.0]  # max(backoff, hint + 1): the 2 s and 4 s backoffs win


async def test_without_a_hint_it_is_plain_exponential_backoff(sleeps):
    err = _rate_limit("Too many requests")
    with patch.object(llm.litellm, "acompletion", AsyncMock(side_effect=[err, err, _ok()])):
        await _call_with_retry({}, 60)
    assert sleeps == [2.0, 4.0]


async def test_service_unavailable_uses_backoff_too(sleeps):
    err = litellm.ServiceUnavailableError(message="high demand", llm_provider="gemini", model="m")
    with patch.object(llm.litellm, "acompletion", AsyncMock(side_effect=[err, _ok("ok")])):
        assert await _call_with_retry({}, 60) == "ok"
    assert sleeps == [2.0]


async def test_gives_up_after_six_attempts_and_raises(sleeps):
    err = _rate_limit("Please retry in 10s")
    mock = AsyncMock(side_effect=err)
    with (
        patch.object(llm.litellm, "acompletion", mock),
        pytest.raises(litellm.RateLimitError),
    ):
        await _call_with_retry({}, 60)
    assert mock.await_count == 6
    assert sleeps == [11.0, 11.0, 11.0, 16.0, 32.0]  # the hint, until the backoff overtakes it


async def test_other_errors_are_not_retried(sleeps):
    mock = AsyncMock(side_effect=ValueError("bad request"))
    with patch.object(llm.litellm, "acompletion", mock), pytest.raises(ValueError):
        await _call_with_retry({}, 60)
    assert mock.await_count == 1
    assert sleeps == []


# --- what counts as transient -------------------------------------------------------------


def _bad_request(message: str) -> litellm.BadRequestError:
    return litellm.BadRequestError(message=message, llm_provider="gemini", model="m")


@pytest.mark.parametrize(
    "exc",
    [
        _rate_limit("slow down"),
        litellm.ServiceUnavailableError(message="x", llm_provider="gemini", model="m"),
        litellm.InternalServerError(message="x", llm_provider="gemini", model="m"),
        litellm.APIConnectionError(message="x", llm_provider="gemini", model="m"),
        _bad_request('{"error": {"code": 429, "message": "quota"}}'),
        RuntimeError("503 Service Unavailable"),
        RuntimeError("HTTP 500 from upstream"),
        RuntimeError("RESOURCE_EXHAUSTED: quota"),
        RuntimeError("status UNAVAILABLE"),
        RuntimeError("The model is Overloaded, try later"),
    ],
)
def test_transient_failures(exc):
    assert is_transient(exc)


@pytest.mark.parametrize(
    "exc",
    [ValueError("bad request"), _bad_request("invalid api key"), TimeoutError(), KeyError("x")],
)
def test_permanent_failures(exc):
    assert not is_transient(exc)


async def test_a_wrapped_429_is_retried(sleeps):
    err = _bad_request('{"code": 429}')
    with patch.object(llm.litellm, "acompletion", AsyncMock(side_effect=[err, _ok("ok")])):
        assert await _call_with_retry({}, 60) == "ok"
    assert sleeps == [2.0]


async def test_backoff_doubles_up_to_the_last_attempt(sleeps):
    err = _rate_limit("busy")
    mock = AsyncMock(side_effect=err)
    with patch.object(llm.litellm, "acompletion", mock), pytest.raises(litellm.RateLimitError):
        await _call_with_retry({}, 60)
    assert sleeps == [2.0, 4.0, 8.0, 16.0, 32.0]


async def test_jitter_stays_within_25_percent(sleeps):
    err = _rate_limit("busy")
    with (
        patch.object(llm, "_jitter", lambda: 1.25),
        patch.object(llm.litellm, "acompletion", AsyncMock(side_effect=[err, _ok()])),
    ):
        await _call_with_retry({}, 60)
    assert sleeps == [2.5]
    assert 0.75 <= llm._jitter() <= 1.25


async def test_a_timeout_is_retried_once_then_fails(sleeps):
    mock = AsyncMock(side_effect=TimeoutError())
    with patch.object(llm.litellm, "acompletion", mock), pytest.raises(TimeoutError):
        await _call_with_retry({}, 60)
    assert mock.await_count == 2


async def test_one_timeout_then_success_returns_the_result(sleeps):
    mock = AsyncMock(side_effect=[TimeoutError(), _ok("fine")])
    with patch.object(llm.litellm, "acompletion", mock):
        assert await _call_with_retry({}, 60) == "fine"
    assert mock.await_count == 2


async def test_a_503_after_a_timeout_still_uses_the_normal_schedule(sleeps):
    err = RuntimeError("503 This model is currently experiencing high demand")
    mock = AsyncMock(side_effect=[err, TimeoutError(), _ok("ok")])
    with patch.object(llm.litellm, "acompletion", mock):
        assert await _call_with_retry({}, 60) == "ok"
    assert sleeps == [2.0]


@pytest.fixture
def clean_timeout_env(monkeypatch):
    monkeypatch.delenv("LLM_TIMEOUT", raising=False)
    monkeypatch.delenv("LLM_TIMEOUT_LIMITS", raising=False)
    return monkeypatch


@pytest.mark.parametrize(
    ("model", "seconds"),
    [
        ("gemma-4-31b-it", 180.0),
        ("gemini-3-pro-preview", 180.0),
        ("gemini-2.5-flash", 90.0),
    ],
)
def test_gemini_timeout_defaults(clean_timeout_env, model, seconds):
    assert llm._get_timeout(GeminiConfig(api_key="k", model=model)) == seconds


def test_openai_and_ollama_timeouts(clean_timeout_env):
    assert llm._get_timeout(OpenAIConfig(api_key="k")) == 60.0
    assert llm._get_timeout(OllamaConfig(timeout=45)) == 45.0


def test_timeout_env_overrides(clean_timeout_env):
    cfg = GeminiConfig(api_key="k", model="gemma-4-31b-it")
    clean_timeout_env.setenv("LLM_TIMEOUT", "120")
    assert llm._get_timeout(cfg) == 120.0
    clean_timeout_env.setenv("LLM_TIMEOUT_LIMITS", '{"gemma-4-31b-it": 240, "other": 10}')
    assert llm._get_timeout(cfg) == 240.0
    assert llm._get_timeout(GeminiConfig(api_key="k", model="gemini-2.5-flash")) == 120.0
    clean_timeout_env.setenv("LLM_TIMEOUT_LIMITS", "not json")
    assert llm._get_timeout(cfg) == 120.0


# --- the outer guard must leave room for those waits ---------------------------------------


def test_call_budget_covers_every_attempt_and_every_wait():
    budget = call_budget(GeminiConfig(api_key="k"))
    assert budget >= 6 * 60 + 5 * llm._MAX_RATE_LIMIT_WAIT
    # The old guard (65 s) would have cancelled the very first rate-limit wait.
    assert budget > 65 + llm._MAX_RATE_LIMIT_WAIT


def test_call_budget_follows_the_ollama_timeout():
    assert call_budget(OllamaConfig(timeout=300)) > call_budget(OpenAIConfig(api_key="k"))


async def test_screener_outer_guard_comes_from_call_budget():
    article = SimpleNamespace(id="a", title="T", abstract="An abstract.")

    async def hangs(config, prompt):
        await asyncio.sleep(5)

    screener = Screener(OpenAIConfig(api_key="k"))
    with (
        patch("litprism.screen.screener.call_budget", return_value=0.05),
        patch("litprism.screen.screener.call_llm", hangs),
        pytest.raises(ScreeningError) as caught,
    ):
        await screener._screen_one(article, Criteria(inclusion=["RCT"]), stage="abstract")
    assert isinstance(caught.value.cause, TimeoutError)


# --- concurrency ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for name in ("LLM_CONCURRENCY", "LLM_PROVIDER", "GEMINI_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)


def test_gemini_defaults_to_low_concurrency():
    assert default_concurrency(GeminiConfig(api_key="k")) == 3


def test_other_providers_keep_ten():
    assert default_concurrency(OpenAIConfig(api_key="k")) == 10
    assert default_concurrency(OllamaConfig()) == 10


def test_env_var_overrides_the_default(monkeypatch):
    monkeypatch.setenv("LLM_CONCURRENCY", "6")
    assert default_concurrency(GeminiConfig(api_key="k")) == 6
    assert default_concurrency(OpenAIConfig(api_key="k")) == 6


@pytest.mark.parametrize("raw", ["", "  ", "abc", "0", "-2", "2.5"])
def test_bad_env_values_fall_back_to_the_default(monkeypatch, raw):
    monkeypatch.setenv("LLM_CONCURRENCY", raw)
    assert default_concurrency(GeminiConfig(api_key="k")) == 3


def test_from_env_uses_the_provider_default(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    assert Screener.from_env()._sem._value == 3


def test_from_env_explicit_concurrency_wins(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("LLM_CONCURRENCY", "6")
    assert Screener.from_env(concurrency=2)._sem._value == 2
    assert Screener.from_env()._sem._value == 6


def test_from_env_openai_is_unchanged(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    assert Screener.from_env()._sem._value == 10


# --- daily quota -------------------------------------------------------------------------

_DAILY = (
    "You exceeded your current quota. quotaId: GenerateRequestsPerDayPerProjectPerModel-FreeTier "
    'quotaValue: 500 "retryDelay": "65288s"'
)


def test_daily_quota_text_is_detected_and_resume_uses_the_hint():
    from datetime import UTC, datetime, timedelta

    from litprism.screen.llm import daily_resume_at, is_daily_quota

    exc = _rate_limit(_DAILY)
    assert is_daily_quota(exc)
    now = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
    assert daily_resume_at(exc, now) == now + timedelta(seconds=65288 + 120)


def test_short_retry_delay_without_perday_is_still_transient():
    from litprism.screen.llm import is_daily_quota

    exc = _rate_limit('You exceeded your current quota "retryDelay": "30s"')
    assert not is_daily_quota(exc)
    assert is_transient(exc)


def test_perday_without_hint_resumes_at_next_pacific_midnight():
    from datetime import UTC, datetime, timedelta
    from zoneinfo import ZoneInfo

    from litprism.screen.llm import daily_resume_at

    exc = _rate_limit("GenerateRequestsPerDayPerProjectPerModel exceeded")
    now = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)  # 04:00 Pacific
    got = daily_resume_at(exc, now)
    assert got == datetime(2026, 12, 31, 0, 0, tzinfo=ZoneInfo("America/Los_Angeles")).astimezone(
        UTC
    ) + timedelta(minutes=2)


async def test_daily_quota_is_raised_at_once_without_retry(sleeps):
    from litprism.screen.llm import DailyQuotaExceeded

    mock = AsyncMock(side_effect=_rate_limit(_DAILY))
    with patch.object(llm.litellm, "acompletion", mock), pytest.raises(DailyQuotaExceeded):
        await _call_with_retry({"model": "gemini/m"}, 5)
    assert mock.call_count == 1
    assert sleeps == []

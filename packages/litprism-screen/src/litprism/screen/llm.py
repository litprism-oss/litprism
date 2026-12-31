"""LLM provider configuration and low-level call wrapper."""

import asyncio
import contextlib
import json
import os
import random
import re
import time
from collections import deque
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal, Protocol
from zoneinfo import ZoneInfo

import litellm
from pydantic import BaseModel
from tenacity import (
    RetryCallState,
    retry,
    retry_if_exception,
    stop_after_attempt,
)


class OpenAIConfig(BaseModel):
    provider: Literal["openai"] = "openai"
    api_key: str
    model: str = "gpt-4o-mini"


class GeminiConfig(BaseModel):
    provider: Literal["gemini"] = "gemini"
    api_key: str
    model: str = "gemini-3.5-flash-lite"


class AzureOpenAIConfig(BaseModel):
    provider: Literal["azure"] = "azure"
    api_key: str
    azure_endpoint: str
    azure_deployment: str
    api_version: str = "2026-03-17"


class OllamaConfig(BaseModel):
    provider: Literal["ollama"] = "ollama"
    base_url: str = "http://localhost:11434"
    model: str = "qwen2.5:7b"
    timeout: float = 300.0


LLMConfig = OpenAIConfig | AzureOpenAIConfig | GeminiConfig | OllamaConfig


SEED = 42


@dataclass
class Usage:
    """Token counts reported by the provider, summed over the calls of one run."""

    input_tokens: int = 0
    output_tokens: int = 0
    reported: bool = False  # False when the provider never said (counts stay None upstream)


# Set by a caller that wants token totals (benchmark runs). The object is shared by every
# call made in that context, including concurrent ones.
usage_sink: ContextVar[Usage | None] = ContextVar("usage_sink", default=None)


# Called with the model name for every request sent to the provider (a caller that counts calls
# per day sets this; it must never raise).
call_observer: Callable[[str], None] | None = None


def _observe_call(model: object) -> None:
    if call_observer is None:
        return
    with contextlib.suppress(Exception):  # counting must not break a call
        call_observer(str(model or ""))


def _record_usage(response: object) -> None:
    sink = usage_sink.get()
    usage = getattr(response, "usage", None)
    if sink is None or usage is None:
        return
    prompt = getattr(usage, "prompt_tokens", None)
    completion = getattr(usage, "completion_tokens", None)
    if isinstance(prompt, int) and isinstance(completion, int):
        sink.input_tokens += prompt
        sink.output_tokens += completion
        sink.reported = True


def with_model(config: "LLMConfig", model: str | None) -> "LLMConfig":
    """The same provider settings with another model (Azure: another deployment)."""
    if not model:
        return config
    if isinstance(config, AzureOpenAIConfig):
        return config.model_copy(update={"azure_deployment": model})
    return config.model_copy(update={"model": model})


_GEMINI_VERSION = re.compile(r"gemini-(\d+)")


def sampling_settings(config: LLMConfig) -> tuple[float | None, int | None]:
    """(temperature, seed) sent with every call; None = not sent (provider default).

    Gemini 3.x keeps its default of 1.0: Google's Gemini 3 guide recommends it and warns that
    lower values can cause looping and degraded output. Everything else gets temperature 0.
    Gemini gets no seed: litellm rejects it for Gemini (UnsupportedParamsError) before the
    request is sent, which failed every call.
    """
    if isinstance(config, GeminiConfig):
        match = _GEMINI_VERSION.search(config.model)
        if match and int(match.group(1)) >= 3:
            return None, None
        return 0.0, None
    return 0.0, SEED


def effective_seed(config: LLMConfig, seed: int | None = None) -> int | None:
    """The seed actually sent: the override, else the default; None where seeds aren't sent."""
    default = sampling_settings(config)[1]
    if default is None:
        return None
    return default if seed is None else seed


def _build_call_kwargs(config: LLMConfig, prompt: str, seed: int | None = None) -> dict:
    """Translate a config + prompt into kwargs for litellm.acompletion."""
    kwargs = _provider_kwargs(config, prompt)
    temperature = sampling_settings(config)[0]
    if temperature is not None:
        kwargs["temperature"] = temperature
    sent_seed = effective_seed(config, seed)
    if sent_seed is not None:
        kwargs["seed"] = sent_seed
    return kwargs


def _provider_kwargs(config: LLMConfig, prompt: str) -> dict:
    messages = [{"role": "user", "content": prompt}]
    if isinstance(config, OpenAIConfig):
        return {"model": config.model, "messages": messages, "api_key": config.api_key}
    if isinstance(config, GeminiConfig):
        # litellm routes "gemini/<model>" to the Google AI Studio API.
        return {
            "model": f"gemini/{config.model}",
            "messages": messages,
            "api_key": config.api_key,
            # Sent as responseMimeType=application/json. Without it Gemini 3.x models
            # sometimes return syntactically broken JSON.
            "response_format": {"type": "json_object"},
        }
    if isinstance(config, AzureOpenAIConfig):
        return {
            "model": f"azure/{config.azure_deployment}",
            "messages": messages,
            "api_key": config.api_key,
            "api_base": config.azure_endpoint,
            "api_version": config.api_version,
        }
    # OllamaConfig
    return {
        "model": f"ollama/{config.model}",
        "messages": messages,
        "api_base": config.base_url,
    }


_DEFAULT_TIMEOUT_OPENAI = 60.0
_DEFAULT_TIMEOUT_GEMINI = 90.0
_DEFAULT_TIMEOUT_THINKING = 180.0  # gemma-* and *-pro models reason at length before answering


def _timeout_overrides() -> dict[str, float]:
    raw = os.environ.get("LLM_TIMEOUT_LIMITS", "").strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except ValueError:
        return {}
    if not isinstance(data, dict):
        return {}
    out: dict[str, float] = {}
    for key, value in data.items():
        try:
            seconds = float(value)
        except (TypeError, ValueError):
            continue
        if seconds > 0:
            out[str(key)] = seconds
    return out


def _get_timeout(config: LLMConfig) -> float:
    """Seconds one attempt may take.

    LLM_TIMEOUT_LIMITS (JSON, model -> seconds) wins for a listed model, then LLM_TIMEOUT, then
    the default for the model family. A timeout is retried once (see _call_with_retry); other
    transient errors use the normal retry schedule.
    """
    if isinstance(config, OllamaConfig):
        return config.timeout
    model = str(getattr(config, "model", "") or "")
    overrides = _timeout_overrides()
    if model in overrides:
        return overrides[model]
    single = os.environ.get("LLM_TIMEOUT", "").strip()
    if single:
        try:
            value = float(single)
        except ValueError:
            value = 0.0
        if value > 0:
            return value
    name = model.split("/")[-1].lower()
    if name.startswith("gemma-") or "-pro" in name:
        return _DEFAULT_TIMEOUT_THINKING
    if name.startswith("gemini"):
        return _DEFAULT_TIMEOUT_GEMINI
    return _DEFAULT_TIMEOUT_OPENAI


_TIMEOUT_ATTEMPTS = 2  # one try plus one retry


_RETRY_ATTEMPTS = 6
# Longest we will wait between attempts for a rate limit to clear.
_MAX_RATE_LIMIT_WAIT = 90.0
_BACKOFF_BASE = 2.0  # waits of 2, 4, 8, 16, 32 s before jitter
_JITTER = 0.25  # +/-25 %, so parallel calls do not retry in lockstep

# Google tells us how long to wait: "Please retry in 36.5s" in the message and
# "retryDelay": "36s" in the error details.
_RETRY_HINT = re.compile(r'retry(?: in|Delay"?\s*:)\s*"?(\d+(?:\.\d+)?)\s*s', re.IGNORECASE)

_TRANSIENT_TYPES = (
    litellm.RateLimitError,
    litellm.ServiceUnavailableError,
    litellm.InternalServerError,
    litellm.APIConnectionError,
)
# litellm sometimes wraps a 429/503 in another exception type (e.g. BadRequestError),
# so the text is checked as well.
_TRANSIENT_TEXT = ("429", "503", "500", "resource_exhausted", "unavailable", "overloaded")


def is_transient(exc: BaseException) -> bool:
    """True if the failure is worth retrying: rate limit, overload, server or connection error."""
    if isinstance(exc, _TRANSIENT_TYPES):
        return True
    text = str(exc).lower()
    return any(marker in text for marker in _TRANSIENT_TEXT)


class DailyQuotaExceeded(Exception):
    """The provider's daily request limit is used up; retrying today is pointless."""

    def __init__(self, resume_at: datetime, model: str | None = None, message: str = "") -> None:
        self.resume_at = resume_at
        self.model = model
        super().__init__(message or f"Daily AI quota reached; resumes at {resume_at.isoformat()}")


_LONG_HINT_SECONDS = 600.0
_RESUME_MARGIN = timedelta(minutes=2)
_PACIFIC = ZoneInfo("America/Los_Angeles")


def is_daily_quota(exc: BaseException) -> bool:
    """True for a rate-limit error that is the per-day quota (or asks for a very long wait)."""
    if isinstance(exc, DailyQuotaExceeded):
        return True
    if not is_transient(exc):
        return False
    text = str(exc)
    if "perday" in text.lower():
        return True
    hint = _retry_hint_seconds(exc)
    return hint is not None and hint > _LONG_HINT_SECONDS


def daily_resume_at(exc: BaseException, now: datetime | None = None) -> datetime:
    """When to try again (UTC): the retry hint + 2 min, else next Pacific midnight + 2 min."""
    now = now or datetime.now(UTC)
    hint = _retry_hint_seconds(exc)
    if hint is not None:
        return now + timedelta(seconds=hint) + _RESUME_MARGIN
    local = now.astimezone(_PACIFIC)
    midnight = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight.astimezone(UTC) + _RESUME_MARGIN


def _retry_hint_seconds(exc: BaseException) -> float | None:
    """Seconds the provider asked us to wait, if the error says so."""
    match = _RETRY_HINT.search(str(exc))
    return float(match.group(1)) if match else None


def _jitter() -> float:
    """Multiplier in [0.75, 1.25]. A seam: tests replace it."""
    return random.uniform(1 - _JITTER, 1 + _JITTER)


def _wait_before_retry(retry_state: RetryCallState) -> float:
    """Jittered exponential backoff, or the provider's own hint (plus a second) if longer.

    A free-tier per-minute quota needs ~30-60 s to reset; a 1-2 s backoff just burns attempts.
    """
    backoff = _BACKOFF_BASE**retry_state.attempt_number * _jitter()
    outcome = retry_state.outcome
    exc = outcome.exception() if outcome is not None else None
    hint = _retry_hint_seconds(exc) if exc is not None else None
    if hint is not None:
        backoff = max(backoff, hint + 1.0)
    return min(backoff, _MAX_RATE_LIMIT_WAIT)


async def _real_sleep(seconds: float) -> None:
    await asyncio.sleep(seconds)


_sleeper = _real_sleep  # a seam tests replace so they don't really wait


async def _sleep(seconds: float) -> None:
    # Looked up at call time: tenacity captures this function when the decorator is built,
    # so patching a module attribute that the decorator references directly has no effect.
    await _sleeper(seconds)


def call_budget(config: LLMConfig) -> float:
    """Upper bound for one call_llm(), retries and rate-limit waits included.

    Each attempt is already bounded by _get_timeout(); this is only the outer safety net.
    """
    attempts, waits = _RETRY_ATTEMPTS, _RETRY_ATTEMPTS - 1
    tries = attempts + _TIMEOUT_ATTEMPTS - 1  # a timeout gets one extra attempt
    budget = _get_timeout(config) * tries + _MAX_RATE_LIMIT_WAIT * waits + 5
    if rpm_for_config(config) is not None:
        budget += _WINDOW_SECONDS * attempts  # each attempt may first wait for a pacing slot
    return budget


# --- Pacing: stay under the provider's requests-per-minute limit ------------------------------

_WINDOW_SECONDS = 60.0
_DEFAULT_GEMINI_RPM = 10


def _model_key(model: object) -> str:
    """The model name without the litellm provider prefix ("gemini/x" -> "x")."""
    name = str(model or "")
    return name.split("/", 1)[1] if "/" in name else name


def _positive_int(value: object) -> int | None:
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def rpm_for(model: object) -> int | None:
    """Requests per minute allowed for the model; None = unpaced.

    LLM_RPM_LIMITS (JSON object, model -> RPM) wins, then LLM_RPM (one number for every model),
    then 10 for Gemini/Gemma models. 0 means unpaced. OpenAI, Azure and Ollama are unpaced.
    """
    name = _model_key(model)
    raw_limits = os.environ.get("LLM_RPM_LIMITS", "").strip()
    if raw_limits:
        with contextlib.suppress(ValueError):
            limits = json.loads(raw_limits)
            if isinstance(limits, dict) and name in limits:
                return _positive_int(limits[name])
    raw_rpm = os.environ.get("LLM_RPM", "").strip()
    if raw_rpm:
        parsed = _positive_int(raw_rpm)
        if parsed is not None or raw_rpm.lstrip("-").isdigit():
            return parsed
    full = str(model or "").lower()
    if full.startswith("gemini/") or name.lower().startswith(("gemini", "gemma")):
        return _DEFAULT_GEMINI_RPM
    return None


def rpm_for_config(config: "LLMConfig") -> int | None:
    """Requests per minute for the model this config sends to."""
    if isinstance(config, GeminiConfig):
        return rpm_for(f"gemini/{config.model}")
    if isinstance(config, OpenAIConfig):
        return rpm_for(config.model)
    if isinstance(config, AzureOpenAIConfig):
        return rpm_for(f"azure/{config.azure_deployment}")
    return rpm_for(f"ollama/{config.model}")


class RateLimiter(Protocol):
    async def acquire(self, model: str) -> None: ...


def _jitter_wait() -> float:
    """A little extra wait so parallel callers do not wake in lockstep. A seam for tests."""
    return random.uniform(0.0, 0.25)


class InProcessLimiter:
    """Sliding window per model, shared by every call in this process."""

    def __init__(self, clock: Callable[[], float] = time.monotonic, sleep=None) -> None:
        self._clock = clock
        self._sleep = sleep or asyncio.sleep
        self._calls: dict[str, deque[float]] = {}

    def _reserve(self, model: str, rpm: int) -> float:
        """0 and the slot is taken, else seconds until the oldest call leaves the window."""
        now = self._clock()
        calls = self._calls.setdefault(model, deque())
        while calls and now - calls[0] >= _WINDOW_SECONDS:
            calls.popleft()
        if len(calls) < rpm:
            calls.append(now)
            return 0.0
        return max(calls[0] + _WINDOW_SECONDS - now, 0.001)

    async def acquire(self, model: str) -> None:
        rpm = rpm_for(model)
        if rpm is None:
            return
        key = _model_key(model)
        while True:
            wait = self._reserve(key, rpm)
            if wait <= 0:
                return
            await self._sleep(wait + _jitter_wait())


_rate_limiter: RateLimiter = InProcessLimiter()


def set_rate_limiter(limiter: RateLimiter | None) -> None:
    """Install the limiter every attempt waits on (None: back to the in-process one)."""
    global _rate_limiter
    _rate_limiter = limiter if limiter is not None else InProcessLimiter()


async def _pace(model: object) -> None:
    """Wait for a free slot. Pacing must never fail a call, so a broken limiter is skipped."""
    try:
        await _rate_limiter.acquire(str(model or ""))
    except asyncio.CancelledError:
        raise
    except Exception:  # noqa: BLE001
        return


@retry(
    retry=retry_if_exception(lambda e: is_transient(e) and not is_daily_quota(e)),
    wait=_wait_before_retry,
    stop=stop_after_attempt(_RETRY_ATTEMPTS),
    sleep=_sleep,
    reraise=True,
)
async def _call_with_retry(kwargs: dict, timeout: float) -> str:
    await _pace(kwargs.get("model"))
    _observe_call(kwargs.get("model"))
    try:
        response = None
        for timeout_try in range(_TIMEOUT_ATTEMPTS):
            try:
                response = await asyncio.wait_for(litellm.acompletion(**kwargs), timeout=timeout)
                break
            except TimeoutError:
                if timeout_try == _TIMEOUT_ATTEMPTS - 1:
                    raise
        assert response is not None
    except Exception as exc:
        if is_daily_quota(exc) and not isinstance(exc, DailyQuotaExceeded):
            raise DailyQuotaExceeded(
                daily_resume_at(exc), str(kwargs.get("model") or ""), str(exc)
            ) from exc
        raise
    _record_usage(response)
    content = response.choices[0].message.content
    if content is None:
        raise ValueError("LLM returned an empty response")
    return content


async def call_llm(config: LLMConfig, prompt: str, seed: int | None = None) -> str:
    """Call the configured LLM and return the raw JSON response string.

    seed overrides the default for this call (a second pass with another seed).
    """
    return await _call_with_retry(_build_call_kwargs(config, prompt, seed), _get_timeout(config))


# Free Gemini keys allow only a few requests a minute; a lower default avoids 429s.
_DEFAULT_CONCURRENCY = {"gemini": 3}
_FALLBACK_CONCURRENCY = 10


def default_concurrency(config: LLMConfig) -> int:
    """LLM_CONCURRENCY if set to a positive integer, else a per-provider default."""
    raw = os.environ.get("LLM_CONCURRENCY", "").strip()
    if raw.isdigit() and int(raw) > 0:
        return int(raw)
    return _DEFAULT_CONCURRENCY.get(config.provider, _FALLBACK_CONCURRENCY)


def _env(name: str, default: str) -> str:
    """Like os.environ.get, but a blank value (`LLM_MODEL=` in a .env) uses the default."""
    return os.environ.get(name) or default


def from_env() -> LLMConfig:
    """Construct an LLMConfig from environment variables."""
    provider = os.environ.get("LLM_PROVIDER", "openai")

    if provider == "openai":
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OPENAI_API_KEY is required when LLM_PROVIDER=openai")
        return OpenAIConfig(
            api_key=api_key,
            model=_env("LLM_MODEL", "gpt-4o-mini"),
        )

    if provider == "gemini":
        api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY is required when LLM_PROVIDER=gemini")
        return GeminiConfig(
            api_key=api_key,
            model=_env("LLM_MODEL", "gemini-3.5-flash-lite"),
        )

    if provider == "azure":
        api_key = os.environ.get("AZURE_API_KEY")
        azure_endpoint = os.environ.get("AZURE_API_BASE")
        azure_deployment = os.environ.get("AZURE_DEPLOYMENT_NAME")
        missing = [
            name
            for name, val in {
                "AZURE_API_KEY": api_key,
                "AZURE_API_BASE": azure_endpoint,
                "AZURE_DEPLOYMENT_NAME": azure_deployment,
            }.items()
            if not val
        ]
        if missing:
            raise ValueError(
                f"Missing required environment variables for Azure: {', '.join(missing)}"
            )
        return AzureOpenAIConfig(
            api_key=api_key,
            azure_endpoint=azure_endpoint,
            azure_deployment=azure_deployment,
            api_version=_env("AZURE_API_VERSION", "2026-03-17"),
        )

    if provider == "ollama":
        return OllamaConfig(
            base_url=_env("OLLAMA_BASE_URL", "http://localhost:11434"),
            model=_env("LLM_MODEL", "llama3.2"),
            timeout=float(_env("OLLAMA_TIMEOUT", "300")),
        )

    raise ValueError(
        f"Unknown LLM_PROVIDER {provider!r}. Must be one of: openai, azure, gemini, ollama"
    )

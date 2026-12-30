"""Batch screening with Google's Batch API (Gemini only).

The same prompts and the same grounding/decision code as live screening, but the requests are
sent as batch jobs: cheaper, with their own large limits, and answered within 24 hours. Nothing
here waits: ``submit`` returns job names, ``check`` reads one job's state and replies, and
``parse`` turns replies into results. The caller (a poller) decides when to look.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from litprism.screen.criteria import Criteria
from litprism.screen.exceptions import ScreeningError
from litprism.screen.grounding import _extract_json, _LLMResponse
from litprism.screen.llm import (
    SEED,
    DailyQuotaExceeded,
    GeminiConfig,
    LLMConfig,
    effective_seed,
    sampling_settings,
)
from litprism.screen.models import ScreenableArticle, ScreeningResult
from litprism.screen.prompts import build_criteria_prompt, build_prompt
from litprism.screen.screener import model_name, result_from_response
from litprism.screen.strategies import (
    _CriteriaResponse,
    build_criteria_hits,
    combine_two_passes,
    decide_from_criteria,
)

# Strategies that can run as one round of independent requests (escalation needs two rounds).
BATCH_STRATEGIES = ("baseline", "two-pass", "per-criterion", "few-shot")

MAX_REQUESTS_PER_JOB = 1_000
MAX_BYTES_PER_JOB = 15 * 1024 * 1024
_REQUEST_OVERHEAD_BYTES = 2_048  # JSON framing, config and metadata around each prompt

Kind = Literal["main", "second", "criteria"]


def supports_batch(config: LLMConfig) -> bool:
    """Only Gemini has a batch path."""
    return isinstance(config, GeminiConfig)


@dataclass
class BatchRequest:
    key: str  # "<article id>|<kind>"; round-trips through the request's metadata
    article_id: str
    kind: Kind
    prompt: str
    seed: int | None = None


@dataclass
class SubmittedJob:
    name: str
    keys: list[str]  # request keys in order, to match replies back


@dataclass
class BatchReply:
    key: str
    text: str | None = None
    error: str | None = None


@dataclass
class JobStatus:
    state: Literal["pending", "running", "succeeded", "failed", "cancelled", "expired"]
    replies: list[BatchReply] = field(default_factory=list)
    error: str | None = None

    @property
    def final(self) -> bool:
        return self.state in ("succeeded", "failed", "cancelled", "expired")


def no_abstract_result(
    config: LLMConfig, article: ScreenableArticle, stage: Literal["abstract", "fulltext"]
) -> ScreeningResult:
    """Records without an abstract get this immediately, in every mode, without a request."""
    return ScreeningResult(
        article_id=article.id,
        decision="uncertain",
        confidence=0.0,
        reasoning="No abstract available — routed to full-text review",
        criteria_hits=[],
        stage=stage,
        model_used=model_name(config),
        llm_provider=config.provider,
        screened_at=datetime.now(UTC),
        human_override=False,
    )


def build_requests(
    articles: list[ScreenableArticle],
    criteria: Criteria,
    stage: Literal["abstract", "fulltext"],
    strategy: str = "baseline",
    *,
    seed: int = SEED,
    examples: list[tuple[str, str, str]] | None = None,
) -> list[BatchRequest]:
    """The requests for the articles that have an abstract (the others need none), in order."""
    if strategy not in BATCH_STRATEGIES:
        raise ValueError(f"Strategy '{strategy}' cannot run as a batch.")
    out: list[BatchRequest] = []
    for article in articles:
        if article.abstract is None:
            continue
        if strategy == "per-criterion":
            out.append(
                BatchRequest(
                    f"{article.id}|criteria",
                    article.id,
                    "criteria",
                    build_criteria_prompt(article, criteria),
                    seed,
                )
            )
            continue
        prompt = build_prompt(
            article, criteria, stage, examples if strategy == "few-shot" else None
        )
        if strategy == "two-pass":
            out.append(BatchRequest(f"{article.id}|main", article.id, "main", prompt, seed))
            out.append(BatchRequest(f"{article.id}|second", article.id, "second", prompt, seed + 1))
        else:
            out.append(BatchRequest(f"{article.id}|main", article.id, "main", prompt, None))
    return out


def split_requests(requests: list[BatchRequest]) -> list[list[BatchRequest]]:
    """Jobs of at most 1,000 requests and about 15 MB each."""
    jobs: list[list[BatchRequest]] = []
    current: list[BatchRequest] = []
    size = 0
    for r in requests:
        weight = len(r.prompt.encode()) + _REQUEST_OVERHEAD_BYTES
        if current and (len(current) >= MAX_REQUESTS_PER_JOB or size + weight > MAX_BYTES_PER_JOB):
            jobs.append(current)
            current, size = [], 0
        current.append(r)
        size += weight
    if current:
        jobs.append(current)
    return jobs


def _client(config: GeminiConfig) -> Any:
    from google import genai

    return genai.Client(api_key=config.api_key)


def _inline_request(config: GeminiConfig, r: BatchRequest) -> dict:
    generation: dict[str, Any] = {"response_mime_type": "application/json"}
    temperature = sampling_settings(config)[0]
    if temperature is not None:
        generation["temperature"] = temperature
    return {
        "contents": [{"role": "user", "parts": [{"text": r.prompt}]}],
        "metadata": {"key": r.key},
        "config": generation,
    }


def submit(
    config: LLMConfig, requests: list[BatchRequest], *, client: Any = None, label: str = "litprism"
) -> list[SubmittedJob]:
    """Create the batch jobs; returns each job's name with its request keys. Blocking."""
    if not isinstance(config, GeminiConfig):
        raise ValueError("Batch needs a Gemini model.")
    client = client or _client(config)
    jobs: list[SubmittedJob] = []
    for i, part in enumerate(split_requests(requests), 1):
        job = client.batches.create(
            model=config.model,
            src=[_inline_request(config, r) for r in part],
            config={"display_name": f"{label}-{i}"},
        )
        jobs.append(SubmittedJob(name=job.name, keys=[r.key for r in part]))
    return jobs


_STATES = {
    "JOB_STATE_QUEUED": "pending",
    "JOB_STATE_PENDING": "pending",
    "JOB_STATE_UNSPECIFIED": "pending",
    "JOB_STATE_UPDATING": "running",
    "JOB_STATE_RUNNING": "running",
    "JOB_STATE_PAUSED": "running",
    "JOB_STATE_CANCELLING": "running",
    "JOB_STATE_SUCCEEDED": "succeeded",
    "JOB_STATE_PARTIALLY_SUCCEEDED": "succeeded",
    "JOB_STATE_FAILED": "failed",
    "JOB_STATE_CANCELLED": "cancelled",
    "JOB_STATE_EXPIRED": "expired",
}


def _state_name(job: Any) -> str:
    state = getattr(job, "state", None)
    return str(getattr(state, "value", state) or "JOB_STATE_UNSPECIFIED")


def _error_text(error: Any) -> str:
    if error is None:
        return ""
    message = getattr(error, "message", None)
    code = getattr(error, "code", None)
    return f"{code} {message}".strip() if message else str(error)


def _reply_text(response: Any) -> str | None:
    text = getattr(response, "text", None)
    if text:
        return text
    for cand in getattr(response, "candidates", None) or []:
        parts = getattr(getattr(cand, "content", None), "parts", None) or []
        joined = "".join(getattr(p, "text", "") or "" for p in parts)
        if joined:
            return joined
    return None


def check(config: LLMConfig, name: str, keys: list[str], *, client: Any = None) -> JobStatus:
    """Read one job. When it succeeded, the replies come with it (in request order)."""
    if not isinstance(config, GeminiConfig):
        raise ValueError("Batch needs a Gemini model.")
    client = client or _client(config)
    job = client.batches.get(name=name)
    state = _STATES.get(_state_name(job), "running")
    status = JobStatus(state=state, error=_error_text(getattr(job, "error", None)) or None)  # type: ignore[arg-type]
    if state != "succeeded":
        return status
    dest = getattr(job, "dest", None)
    inlined = list(getattr(dest, "inlined_responses", None) or [])
    for i, item in enumerate(inlined):
        meta = getattr(item, "metadata", None) or {}
        key = meta.get("key") if isinstance(meta, dict) else None
        key = key or (keys[i] if i < len(keys) else f"?|{i}")
        err = getattr(item, "error", None)
        text = None if err else _reply_text(getattr(item, "response", None))
        if err:
            status.replies.append(BatchReply(key, error=_error_text(err)))
        elif text is None:
            status.replies.append(BatchReply(key, error="The model returned no text."))
        else:
            status.replies.append(BatchReply(key, text=text))
    seen = {r.key for r in status.replies}
    for key in keys:  # a short reply list: the missing ones are errors, not silence
        if key not in seen:
            status.replies.append(
                BatchReply(key, error="Google returned no answer for this record.")
            )
    return status


def cancel(config: LLMConfig, name: str, *, client: Any = None) -> None:
    """Ask Google to cancel a job. Blocking."""
    if not isinstance(config, GeminiConfig):
        raise ValueError("Batch needs a Gemini model.")
    (client or _client(config)).batches.cancel(name=name)


def _criteria_result(
    config: LLMConfig,
    article: ScreenableArticle,
    criteria: Criteria,
    stage: Literal["abstract", "fulltext"],
    raw: str,
    seed: int,
) -> ScreeningResult:
    reply = _CriteriaResponse.model_validate_json(raw)
    hits = build_criteria_hits(reply, criteria, article.title, article.abstract)
    return ScreeningResult(
        article_id=article.id,
        decision=decide_from_criteria(hits),
        confidence=reply.confidence,
        reasoning=reply.reasoning,
        criteria_hits=hits,
        stage=stage,
        model_used=model_name(config),
        llm_provider=config.provider,
        temperature=sampling_settings(config)[0],
        seed=effective_seed(config, seed),
        screened_at=datetime.now(UTC),
    )


def parse(
    config: LLMConfig,
    replies: list[BatchReply],
    articles: dict[str, ScreenableArticle],
    criteria: Criteria,
    stage: Literal["abstract", "fulltext"],
    strategy: str = "baseline",
    *,
    seed: int = SEED,
) -> tuple[list[ScreeningResult], list[ScreeningError]]:
    """Replies → results, through the same grounding and decision code as live screening.

    A per-request error or an unparsable reply becomes a ScreeningError for that record (the
    caller writes the tombstone); it never fails the others. For two-pass, both replies of a
    record must be present, and a failure of either fails the record.
    """
    by_article: dict[str, dict[str, BatchReply]] = {}
    for reply in replies:
        article_id, _, kind = reply.key.rpartition("|")
        by_article.setdefault(article_id, {})[kind] = reply

    results: list[ScreeningResult] = []
    errors: list[ScreeningError] = []
    for article_id, kinds in by_article.items():
        article = articles.get(article_id)
        if article is None:
            continue
        try:
            parsed = []
            for kind in ("main", "second") if strategy == "two-pass" else tuple(kinds):
                reply = kinds.get(kind)
                if reply is None:
                    raise RuntimeError("Google returned no answer for this record.")
                if reply.error or reply.text is None:
                    raise RuntimeError(reply.error or "The model returned no text.")
                raw = _extract_json(reply.text)
                if strategy == "per-criterion":
                    parsed.append(_criteria_result(config, article, criteria, stage, raw, seed))
                else:
                    use_seed = seed + 1 if kind == "second" else seed
                    parsed.append(
                        result_from_response(
                            config,
                            article,
                            stage,
                            _LLMResponse.model_validate_json(raw),
                            use_seed if strategy == "two-pass" else None,
                        )
                    )
            results.append(combine_two_passes(*parsed) if strategy == "two-pass" else parsed[0])
        except DailyQuotaExceeded:
            raise
        except Exception as exc:  # noqa: BLE001 - isolate every record
            errors.append(ScreeningError(article_id=article_id, cause=exc))
    return results, errors

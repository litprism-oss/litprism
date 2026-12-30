"""Screener — concurrency-bounded batch screening with retry and error isolation."""

import asyncio
from datetime import UTC, datetime
from typing import Literal

from litprism.screen.criteria import Criteria
from litprism.screen.exceptions import ScreeningError
from litprism.screen.grounding import (
    _extract_json,
    _LLMResponse,
    derive_decision,
    validate_and_build,
)
from litprism.screen.llm import (
    AzureOpenAIConfig,
    DailyQuotaExceeded,
    LLMConfig,
    call_budget,
    call_llm,
    default_concurrency,
    effective_seed,
    sampling_settings,
    with_model,
)
from litprism.screen.llm import from_env as _llm_from_env
from litprism.screen.models import ScreenableArticle, ScreeningResult
from litprism.screen.prompts import build_prompt
from pydantic import BaseModel

# A reply that isn't parseable JSON is retried this many times in total.
_MAX_ATTEMPTS = 2


def model_name(config: LLMConfig) -> str:
    """The model (Azure: deployment) that answers; the identifier stored with each result."""
    return config.azure_deployment if isinstance(config, AzureOpenAIConfig) else config.model


def result_from_response(
    config: LLMConfig,
    article: ScreenableArticle,
    stage: Literal["abstract", "fulltext"],
    response: _LLMResponse,
    seed: int | None = None,
) -> ScreeningResult:
    """Ground a parsed model reply against the article and build the result. Shared by live
    screening and the batch path, so both decide identically."""
    hits = validate_and_build(response, article.title, article.abstract or "")
    return ScreeningResult(
        article_id=article.id,
        decision=derive_decision(hits),
        confidence=response.confidence,
        reasoning=response.reasoning,
        criteria_hits=hits,
        stage=stage,
        model_used=model_name(config),
        llm_provider=config.provider,
        temperature=sampling_settings(config)[0],
        seed=effective_seed(config, seed),
        screened_at=datetime.now(UTC),
    )


class Screener:
    def __init__(self, llm_config: LLMConfig, concurrency: int = 10) -> None:
        self._config = llm_config
        self._sem = asyncio.Semaphore(concurrency)
        self.calls = 0  # LLM calls made, retries for broken JSON included

    @classmethod
    def from_env(cls, concurrency: int | None = None) -> "Screener":
        """Construct a Screener from environment variables.

        concurrency defaults to LLM_CONCURRENCY, else a per-provider value (3 for Gemini,
        whose free tier rate-limits quickly; 10 otherwise).
        """
        config = _llm_from_env()
        return cls(config, concurrency or default_concurrency(config))

    def use_model(self, model: str | None) -> None:
        """Screen with another model (Azure: deployment) of the same provider; None keeps it."""
        self._config = with_model(self._config, model)

    def derive(self, model: str) -> "Screener":
        """A screener for another model of the same provider that shares this one's concurrency
        limit (so escalation calls obey the same semaphore rules)."""
        child = Screener(with_model(self._config, model))
        child._sem = self._sem  # noqa: SLF001
        return child

    async def _ask(
        self, prompt: str, seed: int | None = None, model: type[BaseModel] = _LLMResponse
    ):
        """Call the LLM and parse its JSON reply.

        Models occasionally return syntactically broken JSON. The next generation almost
        always parses, so retry once instead of recording a permanent error. Transport
        failures are not retried here (see llm._call_with_retry).
        """
        extra = {} if seed is None else {"seed": seed}
        for attempt in range(1, _MAX_ATTEMPTS + 1):
            self.calls += 1
            raw = await asyncio.wait_for(
                call_llm(self._config, prompt, **extra),
                timeout=call_budget(self._config),  # outer guard over retries and rate-limit waits
            )
            try:
                return model.model_validate_json(_extract_json(raw))
            except ValueError:  # includes pydantic.ValidationError
                if attempt == _MAX_ATTEMPTS:
                    raise
        raise AssertionError("unreachable")  # pragma: no cover

    async def _screen_one(
        self,
        article: ScreenableArticle,
        criteria: Criteria,
        stage: Literal["abstract", "fulltext"],
        *,
        seed: int | None = None,
        examples: list[tuple[str, str, str]] | None = None,
    ) -> ScreeningResult:
        """Screen a single article; raises ScreeningError on persistent failure.

        seed overrides the default for this article; examples are few-shot worked examples.
        """
        # AzureOpenAIConfig has no .model field — the deployment name is the identifier.
        model_used = (
            self._config.azure_deployment
            if isinstance(self._config, AzureOpenAIConfig)
            else self._config.model
        )

        if article.abstract is None:
            return ScreeningResult(
                article_id=article.id,
                decision="uncertain",
                confidence=0.0,
                reasoning="No abstract available — routed to full-text review",
                criteria_hits=[],
                stage=stage,
                model_used=model_used,
                llm_provider=self._config.provider,
                screened_at=datetime.now(UTC),
                human_override=False,
            )

        async with self._sem:
            try:
                prompt = build_prompt(article, criteria, stage, examples)
                llm_response = await self._ask(prompt, seed)
                return result_from_response(self._config, article, stage, llm_response, seed)
            except DailyQuotaExceeded:
                raise
            except Exception as exc:
                raise ScreeningError(article_id=article.id, cause=exc) from exc

    async def ascreen_batch(
        self,
        articles: list[ScreenableArticle],
        criteria: Criteria,
        stage: Literal["abstract", "fulltext"] = "abstract",
    ) -> tuple[list[ScreeningResult], list[ScreeningError]]:
        """
        Screen a batch of articles concurrently.

        Returns (results, errors). A failure on one article never aborts
        the rest of the batch.
        """
        tasks = [self._screen_one(a, criteria, stage) for a in articles]
        outcomes = await asyncio.gather(*tasks, return_exceptions=True)
        for outcome in outcomes:
            if isinstance(outcome, DailyQuotaExceeded):
                raise outcome
        results = [o for o in outcomes if isinstance(o, ScreeningResult)]
        errors = [o for o in outcomes if isinstance(o, ScreeningError)]
        return results, errors

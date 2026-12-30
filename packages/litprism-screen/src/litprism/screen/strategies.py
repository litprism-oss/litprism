"""Screening strategies compared on the benchmarks.

Every strategy turns a list of articles into the usual ``ScreeningResult`` list, so scoring and
the UI need no special cases. Reviews keep using ``Screener.ascreen_batch`` (the baseline); the
others exist to measure whether they find more relevant records. Records without an abstract stay
``uncertain`` without a call, in every strategy.
"""

from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal, Protocol

from litprism.screen.criteria import Criteria
from litprism.screen.exceptions import ScreeningError
from litprism.screen.llm import (
    SEED,
    AzureOpenAIConfig,
    DailyQuotaExceeded,
    effective_seed,
    sampling_settings,
)
from litprism.screen.models import (
    CriteriaAssessment,
    CriteriaHit,
    ScreenableArticle,
    ScreeningResult,
)
from litprism.screen.prompts import CRITERIA_PROMPT_VERSION, build_criteria_prompt
from litprism.screen.screener import Screener
from pydantic import BaseModel, Field

STRATEGY_NAMES = (
    "baseline",
    "two-pass",
    "per-criterion",
    "few-shot",
    "escalate",
    "two-pass-escalate",
)
ESCALATION_STRATEGIES = ("escalate", "two-pass-escalate")
ESCALATE_EXCLUDE_BELOW = 0.6  # a confident exclude is trusted; a shaky one is asked again
FEW_SHOT_PER_CLASS = 3  # up to 3 included and 3 excluded examples


@dataclass
class StrategyRun:
    results: list[ScreeningResult]
    errors: list[ScreeningError]
    excluded_ids: set[str] = field(default_factory=set)  # held out of scoring (few-shot examples)


@dataclass
class StrategyConfig:
    screener: Screener
    stage: Literal["abstract", "fulltext"] = "abstract"
    seed: int = SEED
    # Known labels (article id -> relevant). Only few-shot reads them, to pick its examples.
    labels: dict[str, bool] | None = None
    # All records of the dataset when screening runs in chunks, so few-shot picks its examples
    # from the whole set and not from the chunk at hand. None = the articles passed in.
    pool: list[ScreenableArticle] | None = None
    # The stronger model that re-asks unsure records (escalation strategies only).
    escalation_model: str | None = None


class Strategy(Protocol):
    name: str
    calls_per_record: int

    async def screen(
        self, articles: list[ScreenableArticle], criteria: Criteria, *, config: StrategyConfig
    ) -> StrategyRun: ...


def _model_used(screener: Screener) -> str:
    cfg = screener._config  # noqa: SLF001 - same package
    return cfg.azure_deployment if isinstance(cfg, AzureOpenAIConfig) else cfg.model


async def _gather(coros) -> tuple[list, list[ScreeningError]]:
    outcomes = await asyncio.gather(*coros, return_exceptions=True)
    results = [o for o in outcomes if isinstance(o, ScreeningResult)]
    errors = [o for o in outcomes if isinstance(o, ScreeningError)]
    unexpected = [o for o in outcomes if isinstance(o, BaseException) and o not in errors]
    if unexpected:
        raise unexpected[0]
    return results, errors


class Baseline:
    name = "baseline"
    calls_per_record = 1

    async def screen(self, articles, criteria, *, config):
        results, errors = await config.screener.ascreen_batch(articles, criteria, config.stage)
        return StrategyRun(results, errors)


def combine_two_passes(first: ScreeningResult, second: ScreeningResult) -> ScreeningResult:
    """Same decision twice keeps it; a disagreement is routed to a person as uncertain."""
    if first.decision == second.decision:
        return first
    return first.model_copy(
        update={
            "decision": "uncertain",
            "confidence": min(first.confidence, second.confidence),
            "reasoning": (
                f"The two passes disagreed (first: {first.decision}, second: {second.decision}), "
                f"so a person should decide. First pass: {first.reasoning} "
                f"Second pass: {second.reasoning}"
            ),
        }
    )


class TwoPass:
    name = "two-pass"
    calls_per_record = 2

    async def screen(self, articles, criteria, *, config):
        s = config.screener

        async def one(article):
            if article.abstract is None:  # no call, same rule as the baseline
                return await s._screen_one(article, criteria, config.stage)
            a, b = await asyncio.gather(
                s._screen_one(article, criteria, config.stage, seed=config.seed),
                s._screen_one(article, criteria, config.stage, seed=config.seed + 1),
            )
            return combine_two_passes(a, b)

        results, errors = await _gather([one(a) for a in articles])
        return StrategyRun(results, errors)


# --- per-criterion ------------------------------------------------------------------------


class _CriterionVerdict(BaseModel):
    criterion: str
    criterion_type: Literal["inclusion", "exclusion"]
    verdict: Literal["met", "not_met", "unclear"]
    supporting_quote: str | None = None
    quote_location: Literal["title", "abstract"] | None = None


class _CriteriaResponse(BaseModel):
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str
    criteria: list[_CriterionVerdict]


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


def build_criteria_hits(
    response: _CriteriaResponse, criteria: Criteria, title: str, abstract: str | None
) -> list[CriteriaHit]:
    """One hit per criterion of the review, in order. A verdict without a quote that is really in
    the title or abstract (or no answer for the criterion) counts as unclear."""
    haystack = _norm(f"{title} {abstract or ''}")
    by_text = {(_norm(v.criterion), v.criterion_type): v for v in response.criteria}
    hits: list[CriteriaHit] = []
    for kind, texts in (("inclusion", criteria.inclusion), ("exclusion", criteria.exclusion)):
        for text in texts:
            v = by_text.get((_norm(text), kind))
            quote = (v.supporting_quote or "").strip() if v else ""
            grounded = bool(quote) and _norm(quote) in haystack
            if v is not None and v.verdict != "unclear" and grounded:
                hits.append(
                    CriteriaHit(
                        criterion=text,
                        criterion_type=kind,
                        assessment=(
                            CriteriaAssessment.CONFIRMED
                            if v.verdict == "met"
                            else CriteriaAssessment.REFUTED
                        ),
                        supporting_quote=quote,
                        quote_location=v.quote_location,
                    )
                )
                continue
            if v is None:
                reason = "The model gave no answer for this criterion"
            elif v.verdict == "unclear":
                reason = "The abstract does not say"
            else:
                reason = "The model's quote was not found in the title or abstract"
            hits.append(
                CriteriaHit(
                    criterion=text,
                    criterion_type=kind,
                    assessment=CriteriaAssessment.UNASSESSABLE,
                    unassessable_reason=reason,
                )
            )
    return hits


def decide_from_criteria(hits: list[CriteriaHit]) -> Literal["include", "exclude", "uncertain"]:
    """Code, not the model, combines the verdicts (all quotes already grounded):
    a met exclusion or an unmet inclusion excludes; every inclusion met includes; else uncertain."""
    inclusion = [h for h in hits if h.criterion_type == "inclusion"]
    exclusion = [h for h in hits if h.criterion_type == "exclusion"]
    if any(h.assessment == CriteriaAssessment.CONFIRMED for h in exclusion):
        return "exclude"
    if any(h.assessment == CriteriaAssessment.REFUTED for h in inclusion):
        return "exclude"
    if all(h.assessment == CriteriaAssessment.CONFIRMED for h in inclusion):
        return "include"
    return "uncertain"


class PerCriterion:
    name = "per-criterion"
    calls_per_record = 1

    async def screen(self, articles, criteria, *, config):
        s = config.screener
        model = _model_used(s)
        temperature = sampling_settings(s._config)[0]  # noqa: SLF001

        async def one(article):
            if article.abstract is None:
                return await s._screen_one(article, criteria, config.stage)
            async with s._sem:  # noqa: SLF001
                try:
                    reply = await s._ask(  # noqa: SLF001
                        build_criteria_prompt(article, criteria),
                        config.seed,
                        _CriteriaResponse,
                    )
                    hits = build_criteria_hits(reply, criteria, article.title, article.abstract)
                    return ScreeningResult(
                        article_id=article.id,
                        decision=decide_from_criteria(hits),
                        confidence=reply.confidence,
                        reasoning=reply.reasoning,
                        criteria_hits=hits,
                        stage=config.stage,
                        model_used=model,
                        llm_provider=s._config.provider,  # noqa: SLF001
                        temperature=temperature,
                        seed=effective_seed(s._config, config.seed),  # noqa: SLF001
                        screened_at=datetime.now(UTC),
                    )
                except DailyQuotaExceeded:
                    raise
                except Exception as exc:
                    raise ScreeningError(article_id=article.id, cause=exc) from exc

        results, errors = await _gather([one(a) for a in articles])
        return StrategyRun(results, errors)


# --- few-shot -----------------------------------------------------------------------------


def pick_examples(
    articles: list[ScreenableArticle], labels: dict[str, bool], seed: int
) -> list[ScreenableArticle]:
    """Up to 3 included and 3 excluded records that have an abstract, chosen with a fixed seed."""
    rng = random.Random(seed)
    usable = sorted((a for a in articles if a.abstract and a.id in labels), key=lambda a: a.id)
    picked: list[ScreenableArticle] = []
    for wanted in (True, False):
        pool = [a for a in usable if labels[a.id] is wanted]
        picked += rng.sample(pool, min(FEW_SHOT_PER_CLASS, len(pool)))
    return picked


class FewShot:
    name = "few-shot"
    calls_per_record = 1

    async def screen(self, articles, criteria, *, config):
        labels = config.labels or {}
        shots = pick_examples(config.pool or articles, labels, config.seed)
        shot_ids = {a.id for a in shots}
        examples = [
            (a.title, a.abstract or "", "include" if labels[a.id] else "exclude") for a in shots
        ]
        rest = [a for a in articles if a.id not in shot_ids]
        held_out = shot_ids & {a.id for a in articles}
        s = config.screener
        results, errors = await _gather(
            [s._screen_one(a, criteria, config.stage, examples=examples) for a in rest]  # noqa: SLF001
        )
        return StrategyRun(results, errors, excluded_ids=held_out)


# --- escalation ---------------------------------------------------------------------------


def needs_escalation(result: ScreeningResult) -> bool:
    """Unsure answers go to the stronger model; includes never do (a person reads them)."""
    if result.decision == "uncertain":
        return True
    return result.decision == "exclude" and result.confidence < ESCALATE_EXCLUDE_BELOW


async def _escalate(
    article, criteria, config: StrategyConfig, first: ScreeningResult, escalator: Screener
) -> ScreeningResult:
    before = escalator.calls
    try:
        second = await escalator._screen_one(article, criteria, config.stage, seed=config.seed)  # noqa: SLF001
    finally:
        config.screener.calls += escalator.calls - before
    note = (
        f"Checked again by {second.model_used} (first answer: {first.decision}, "
        f"confidence {first.confidence:g})."
    )
    return second.model_copy(
        update={
            "model_used": f"{first.model_used} → {second.model_used}",
            "reasoning": f"{note} {second.reasoning}",
            "escalated": True,
        }
    )


class _EscalatingStrategy:
    name = ""
    calls_per_record = 1

    async def _first(self, article, criteria, config) -> ScreeningResult:
        raise NotImplementedError

    async def screen(self, articles, criteria, *, config):
        s = config.screener
        target = (config.escalation_model or "").strip()
        if not target:
            raise ValueError("An escalation model is required for this strategy")
        if target == _model_used(s):
            raise ValueError("The escalation model must differ from the run model")
        escalator = s.derive(target)

        async def one(article):
            first = await self._first(article, criteria, config)
            if article.abstract is None or not self._wants(first):
                return first
            return await _escalate(article, criteria, config, first, escalator)

        results, errors = await _gather([one(a) for a in articles])
        return StrategyRun(results, errors)

    def _wants(self, first: ScreeningResult) -> bool:
        return needs_escalation(first)


class Escalate(_EscalatingStrategy):
    name = "escalate"
    calls_per_record = 1

    async def _first(self, article, criteria, config):
        return await config.screener._screen_one(  # noqa: SLF001
            article, criteria, config.stage, seed=config.seed
        )


class TwoPassEscalate(_EscalatingStrategy):
    name = "two-pass-escalate"
    calls_per_record = 2

    async def _first(self, article, criteria, config):
        s = config.screener
        if article.abstract is None:
            return await s._screen_one(article, criteria, config.stage)  # noqa: SLF001
        a, b = await asyncio.gather(
            s._screen_one(article, criteria, config.stage, seed=config.seed),  # noqa: SLF001
            s._screen_one(article, criteria, config.stage, seed=config.seed + 1),  # noqa: SLF001
        )
        # A disagreement becomes `uncertain`, which the escalation rule then catches.
        return combine_two_passes(a, b)


_STRATEGIES: dict[str, Strategy] = {
    s.name: s
    for s in (
        Baseline(),
        TwoPass(),
        PerCriterion(),
        FewShot(),
        Escalate(),
        TwoPassEscalate(),
    )
}


def get_strategy(name: str) -> Strategy:
    try:
        return _STRATEGIES[name]
    except KeyError:
        raise ValueError(
            f"Unknown strategy {name!r}. Choose one of: {', '.join(STRATEGY_NAMES)}"
        ) from None


def prompt_version_of(name: str) -> str:
    return CRITERIA_PROMPT_VERSION if name == "per-criterion" else "1"

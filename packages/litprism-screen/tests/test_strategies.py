"""Strategies with a fake LLM (canned JSON); no network."""

import json
from dataclasses import dataclass
from unittest.mock import patch

import pytest
from litprism.screen.criteria import Criteria
from litprism.screen.llm import OpenAIConfig, Usage, _record_usage, usage_sink, with_model
from litprism.screen.screener import Screener
from litprism.screen.strategies import (
    STRATEGY_NAMES,
    StrategyConfig,
    decide_from_criteria,
    get_strategy,
    pick_examples,
)

_PATCH = "litprism.screen.screener.call_llm"
ABSTRACT = "A randomised trial of adults with Wilson disease treated with zinc."
CRITERIA = Criteria(inclusion=["Wilson disease", "Randomised trial"], exclusion=["Animal study"])


@dataclass
class A:
    id: str
    title: str
    abstract: str | None


def _hits(assess_incl="confirmed", assess_excl="refuted"):
    def one(c, t, a):
        q = "Wilson disease" if a != "unassessable" else None
        return {
            "criterion": c,
            "criterion_type": t,
            "assessment": a,
            "supporting_quote": q,
            "quote_location": "abstract" if q else None,
            "unassessable_reason": None if q else "not stated",
        }

    return [
        one("Wilson disease", "inclusion", assess_incl),
        one("Randomised trial", "inclusion", assess_incl),
        one("Animal study", "exclusion", assess_excl),
    ]


def _baseline_reply(include=True):
    return json.dumps(
        {
            "confidence": 0.9,
            "reasoning": "r-in" if include else "r-out",
            "criteria_hits": _hits("confirmed" if include else "refuted"),
        }
    )


def cfg():
    return StrategyConfig(Screener(OpenAIConfig(api_key="k")))


async def test_unknown_strategy():
    with pytest.raises(ValueError):
        get_strategy("nope")
    assert [get_strategy(n).name for n in STRATEGY_NAMES] == list(STRATEGY_NAMES)


async def test_baseline_one_call_each_and_no_abstract_no_call():
    arts = [A("1", "Wilson disease zinc", ABSTRACT), A("2", "t", None)]
    c = cfg()
    with patch(_PATCH, return_value=_baseline_reply()) as m:
        run = await get_strategy("baseline").screen(arts, CRITERIA, config=c)
    assert m.call_count == 1
    assert {r.article_id: r.decision for r in run.results} == {"1": "include", "2": "uncertain"}


async def test_two_pass_same_answer_keeps_decision_and_uses_two_seeds():
    seeds = []

    async def fake(config, prompt, seed=None):
        seeds.append(seed)
        return _baseline_reply()

    with patch(_PATCH, fake):
        run = await get_strategy("two-pass").screen(
            [A("1", "Wilson disease zinc", ABSTRACT), A("2", "t", None)], CRITERIA, config=cfg()
        )
    assert sorted(seeds) == [42, 43]  # the no-abstract record made no call
    assert {r.article_id: r.decision for r in run.results} == {"1": "include", "2": "uncertain"}


async def test_two_pass_disagreement_is_uncertain_and_names_both():
    replies = iter([_baseline_reply(True), _baseline_reply(False)])

    async def fake(config, prompt, seed=None):
        return next(replies)

    with patch(_PATCH, fake):
        run = await get_strategy("two-pass").screen(
            [A("1", "Wilson disease zinc", ABSTRACT)], CRITERIA, config=cfg()
        )
    (r,) = run.results
    assert r.decision == "uncertain"
    assert "include" in r.reasoning and "exclude" in r.reasoning


def _crit_reply(verdicts: dict[str, str], quote="Wilson disease"):
    kinds = {
        "Wilson disease": "inclusion",
        "Randomised trial": "inclusion",
        "Animal study": "exclusion",
    }
    return json.dumps(
        {
            "confidence": 0.8,
            "reasoning": "x",
            "criteria": [
                {
                    "criterion": c,
                    "criterion_type": kinds[c],
                    "verdict": v,
                    "supporting_quote": None if v == "unclear" else quote,
                    "quote_location": None if v == "unclear" else "abstract",
                }
                for c, v in verdicts.items()
            ],
        }
    )


def _v(a, b, c):
    return {"Wilson disease": a, "Randomised trial": b, "Animal study": c}


@pytest.mark.parametrize(
    ("verdicts", "expected"),
    [
        (_v("met", "met", "not_met"), "include"),
        (_v("met", "met", "unclear"), "include"),
        (_v("met", "met", "met"), "exclude"),
        (_v("met", "not_met", "not_met"), "exclude"),
        (_v("met", "unclear", "not_met"), "uncertain"),
    ],
)
async def test_per_criterion_combination(verdicts, expected):
    with patch(_PATCH, return_value=_crit_reply(verdicts)):
        run = await get_strategy("per-criterion").screen(
            [A("1", "t", ABSTRACT)], CRITERIA, config=cfg()
        )
    (r,) = run.results
    assert r.decision == expected
    assert len(r.criteria_hits) == 3


async def test_per_criterion_ungrounded_quote_counts_as_unclear():
    reply = _crit_reply(
        {"Wilson disease": "met", "Randomised trial": "met", "Animal study": "met"},
        quote="a phrase that is nowhere in the text",
    )
    with patch(_PATCH, return_value=reply):
        run = await get_strategy("per-criterion").screen(
            [A("1", "t", ABSTRACT)], CRITERIA, config=cfg()
        )
    (r,) = run.results
    assert r.decision == "uncertain"  # nothing grounded: no exclusion, inclusions unclear
    assert all(h.assessment.value == "unassessable" for h in r.criteria_hits)


async def test_per_criterion_missing_answer_is_unclear():
    reply = _crit_reply({"Wilson disease": "met"})
    with patch(_PATCH, return_value=reply):
        run = await get_strategy("per-criterion").screen(
            [A("1", "t", ABSTRACT)], CRITERIA, config=cfg()
        )
    assert run.results[0].decision == "uncertain"


def test_decide_from_criteria_without_inclusion_hits_is_include():
    assert decide_from_criteria([]) == "include"


def _pool():
    return [A(str(i), f"Title {i}", f"Abstract {i}") for i in range(20)]


def test_pick_examples_three_and_three_fixed_seed_and_needs_abstract():
    arts = _pool() + [A("x", "no abstract", None)]
    labels = {a.id: int(a.id) % 2 == 0 for a in arts if a.id != "x"}
    labels["x"] = True
    one = pick_examples(arts, labels, 42)
    assert len(one) == 6 and "x" not in {a.id for a in one}
    assert sum(labels[a.id] for a in one) == 3
    assert [a.id for a in one] == [a.id for a in pick_examples(arts, labels, 42)]


async def test_few_shot_puts_examples_in_prompt_and_holds_them_out():
    arts = _pool()
    labels = {a.id: int(a.id) % 2 == 0 for a in arts}
    prompts = []

    async def fake(config, prompt, seed=None):
        prompts.append(prompt)
        return _baseline_reply()

    with patch(_PATCH, fake):
        run = await get_strategy("few-shot").screen(
            arts,
            CRITERIA,
            config=StrategyConfig(Screener(OpenAIConfig(api_key="k")), labels=labels),
        )
    assert len(run.excluded_ids) == 6
    assert len(run.results) == 14 and not {r.article_id for r in run.results} & run.excluded_ids
    assert all("Example 6:" in p and "Decision by the review team: include" in p for p in prompts)


async def test_few_shot_without_labels_is_plain_baseline_prompt():
    prompts = []

    async def fake(config, prompt, seed=None):
        prompts.append(prompt)
        return _baseline_reply()

    with patch(_PATCH, fake):
        run = await get_strategy("few-shot").screen(_pool()[:2], CRITERIA, config=cfg())
    assert not run.excluded_ids and "Example 1:" not in prompts[0]


def test_with_model_and_usage():
    assert with_model(OpenAIConfig(api_key="k"), "gpt-x").model == "gpt-x"
    assert with_model(OpenAIConfig(api_key="k"), None).model == "gpt-4o-mini"

    class R:
        class usage:  # noqa: N801
            prompt_tokens = 10
            completion_tokens = 4

    sink = Usage()
    token = usage_sink.set(sink)
    try:
        _record_usage(R())
    finally:
        usage_sink.reset(token)
    assert (sink.input_tokens, sink.output_tokens, sink.reported) == (10, 4, True)


async def test_few_shot_in_chunks_picks_examples_from_the_whole_pool():
    arts = _pool()
    labels = {a.id: int(a.id) % 2 == 0 for a in arts}

    async def fake(config, prompt, seed=None):
        return _baseline_reply()

    c = StrategyConfig(Screener(OpenAIConfig(api_key="k")), labels=labels, pool=arts)
    held, scored = set(), []
    with patch(_PATCH, fake):
        for i in range(0, 20, 5):
            run = await get_strategy("few-shot").screen(arts[i : i + 5], CRITERIA, config=c)
            held |= run.excluded_ids
            scored += [r.article_id for r in run.results]
    assert len(held) == 6 and len(scored) == 14 and not held & set(scored)


async def test_compare_report_is_a_markdown_table():
    from litprism.screen import compare

    records = [compare._Rec(str(i), f"t{i}", ABSTRACT, i % 2 == 0) for i in range(8)]

    async def fake(config, prompt, seed=None):
        return _baseline_reply()

    real = Screener(OpenAIConfig(api_key="k"))
    with (
        patch(_PATCH, fake),
        patch("litprism.screen.screener.Screener.from_env", return_value=real),
    ):
        row = await compare.run_one("Demo", records, CRITERIA, "baseline", None)
    report = compare.markdown([row])
    assert "| baseline | gpt-4o-mini | 100.0% |" in report and "**Demo**" in report
    assert row.calls == 8

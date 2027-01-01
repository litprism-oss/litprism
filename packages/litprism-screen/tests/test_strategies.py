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


async def test_compare_repeats_report_mean_and_range():
    from litprism.screen import compare
    from litprism.screen.benchmark import Metrics

    def m(recall):
        return Metrics(10, 5, 0, recall, 0.5, 0.5, 0.4, 1)

    row = compare.Row(
        "Demo", "baseline", "x", m(0.8), 30, 3.0, 0, passes=[m(0.72), m(0.8), m(0.85)]
    )
    report = compare.markdown([row])
    assert "79.0% (72.0–85.0)" in report and "mean (min–max)" in report


async def test_compare_criteria_file_is_loaded_and_passed_through(tmp_path):
    import argparse
    import json as _json

    from litprism.screen import compare

    crit = tmp_path / "c.json"
    crit.write_text(_json.dumps({"inclusion": ["Reworded I1"], "exclusion": []}))
    ds = tmp_path / "d.json"
    ds.write_text(
        _json.dumps(
            {
                "name": "Demo",
                "criteria": {"inclusion": ["Published"], "exclusion": []},
                "records": [{"title": "t", "abstract": ABSTRACT, "label": True}],
            }
        )
    )
    seen = []

    async def fake_run_one(name, records, criteria, strategy, model):
        seen.append(criteria.inclusion)
        from litprism.screen.benchmark import Metrics

        return compare.Row(name, strategy, "m", Metrics(1, 1, 0, 1.0, 1.0, 0.0, 0.0, 0), 1, 0.1, 0)

    def args(**kw):
        return argparse.Namespace(
            datasets=[ds],
            strategies="baseline",
            model="",
            repeats=1,
            criteria_file=None,
            criteria_label="",
            **kw,
        )

    with patch.object(compare, "run_one", fake_run_one):
        plain = await compare._main(args())
        a = args()
        a.criteria_file, a.criteria_label = crit, "My wording"
        variant = await compare._main(a)
    assert seen == [["Published"], ["Reworded I1"]]
    assert "Criteria wording" not in plain and "**My wording**" in variant


def test_compare_criteria_file_needs_an_inclusion_criterion(tmp_path):
    import pytest
    from litprism.screen import compare

    bad = tmp_path / "b.json"
    bad.write_text('{"inclusion": [], "exclusion": []}')
    with pytest.raises(SystemExit):
        compare.load_criteria_file(bad)


# --- escalation ---------------------------------------------------------------------------


def _reply(kind: str, confidence: float = 0.9) -> str:
    assess = {"include": "confirmed", "exclude": "refuted", "uncertain": "unassessable"}[kind]
    return json.dumps(
        {
            "confidence": confidence,
            "reasoning": f"r-{kind}",
            "criteria_hits": _hits(assess, "refuted" if kind != "uncertain" else "unassessable"),
        }
    )


def esc_cfg(model="strong-model"):
    return StrategyConfig(Screener(OpenAIConfig(api_key="k")), escalation_model=model)


def _scripted(first, strong="include", first_conf=0.9):
    """Cheap model (gpt-4o-mini) answers `first`; the stronger model answers `strong`."""
    calls: list[str] = []

    async def fake(config, prompt, seed=None):
        calls.append(config.model)
        if config.model == "strong-model":
            return _reply(strong, 0.95)
        return _reply(first, first_conf)

    return fake, calls


async def test_escalate_uncertain_goes_to_stronger_model():
    fake, calls = _scripted("uncertain", "include")
    with patch(_PATCH, fake):
        run = await get_strategy("escalate").screen(
            [A("1", "Wilson disease zinc", ABSTRACT)], CRITERIA, config=esc_cfg()
        )
    (r,) = run.results
    assert calls == ["gpt-4o-mini", "strong-model"]
    assert r.decision == "include" and r.escalated
    assert r.model_used == "gpt-4o-mini → strong-model"
    assert r.reasoning.startswith(
        "Checked again by strong-model (first answer: uncertain, confidence 0.9)."
    )


async def test_escalate_low_confidence_exclude_is_escalated():
    fake, calls = _scripted("exclude", "include", first_conf=0.59)
    with patch(_PATCH, fake):
        run = await get_strategy("escalate").screen(
            [A("1", "t", ABSTRACT)], CRITERIA, config=esc_cfg()
        )
    assert len(calls) == 2 and run.results[0].escalated


@pytest.mark.parametrize(("first", "conf"), [("exclude", 0.6), ("exclude", 0.95), ("include", 0.1)])
async def test_escalate_confident_exclude_and_every_include_stay(first, conf):
    fake, calls = _scripted(first, first_conf=conf)
    with patch(_PATCH, fake):
        run = await get_strategy("escalate").screen(
            [A("1", "t", ABSTRACT)], CRITERIA, config=esc_cfg()
        )
    assert calls == ["gpt-4o-mini"]
    assert not run.results[0].escalated
    assert run.results[0].model_used == "gpt-4o-mini"


async def test_escalate_no_abstract_makes_no_call():
    fake, calls = _scripted("uncertain")
    with patch(_PATCH, fake):
        run = await get_strategy("escalate").screen([A("1", "t", None)], CRITERIA, config=esc_cfg())
    assert calls == [] and run.results[0].decision == "uncertain" and not run.results[0].escalated


async def test_escalate_error_is_not_escalated():
    calls = []

    async def fake(config, prompt, seed=None):
        calls.append(config.model)
        raise RuntimeError("boom")

    with patch(_PATCH, fake):
        run = await get_strategy("escalate").screen(
            [A("1", "t", ABSTRACT)], CRITERIA, config=esc_cfg()
        )
    assert run.results == [] and len(run.errors) == 1
    assert set(calls) == {"gpt-4o-mini"}


async def test_two_pass_escalate_disagreement_is_escalated():
    answers = iter([_reply("include"), _reply("exclude")])
    calls = []

    async def fake(config, prompt, seed=None):
        calls.append(config.model)
        return _reply("exclude", 0.95) if config.model == "strong-model" else next(answers)

    with patch(_PATCH, fake):
        run = await get_strategy("two-pass-escalate").screen(
            [A("1", "t", ABSTRACT)], CRITERIA, config=esc_cfg()
        )
    assert calls.count("strong-model") == 1 and calls.count("gpt-4o-mini") == 2
    r = run.results[0]
    assert r.decision == "exclude" and r.escalated
    assert "first answer: uncertain" in r.reasoning


async def test_two_pass_escalate_agreeing_confident_answers_are_not_escalated():
    fake, calls = _scripted("include")
    with patch(_PATCH, fake):
        run = await get_strategy("two-pass-escalate").screen(
            [A("1", "t", ABSTRACT)], CRITERIA, config=esc_cfg()
        )
    assert calls == ["gpt-4o-mini"] * 2 and not run.results[0].escalated


async def test_escalation_model_required_and_must_differ():
    with pytest.raises(ValueError, match="required"):
        await get_strategy("escalate").screen(
            [A("1", "t", ABSTRACT)], CRITERIA, config=esc_cfg(model=None)
        )
    with pytest.raises(ValueError, match="differ"):
        await get_strategy("escalate").screen(
            [A("1", "t", ABSTRACT)], CRITERIA, config=esc_cfg(model="gpt-4o-mini")
        )


async def test_escalation_calls_are_counted_on_the_run_screener():
    fake, _ = _scripted("uncertain", "include")
    c = esc_cfg()
    with patch(_PATCH, fake):
        await get_strategy("escalate").screen([A("1", "t", ABSTRACT)], CRITERIA, config=c)
    assert c.screener.calls == 2

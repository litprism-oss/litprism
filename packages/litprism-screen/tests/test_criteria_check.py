"""Criteria check — fake LLM, no network."""

import json
from unittest.mock import AsyncMock, patch

import pytest
from litprism.screen.criteria import Criteria
from litprism.screen.criteria_check import (
    MAX_ISSUES,
    SampleArticle,
    build_check_prompt,
    check_criteria,
)
from litprism.screen.llm import OpenAIConfig

_PATCH = "litprism.screen.criteria_check.call_llm"
_CONFIG = OpenAIConfig(api_key="k")
_CRITERIA = Criteria(
    inclusion=["Controlled study (or a comparative observational study)"],
    exclusion=["Animal study"],
)


def _issue(sev="low", crit="Controlled study (or a comparative observational study)"):
    return {
        "criterion": crit,
        "kind": "ambiguous",
        "question": "Does a cohort comparing two treatments count?",
        "options": [
            {"label": "Yes", "rewrite": crit + ", including one cohort comparing treatments"},
            {"label": "No", "rewrite": crit + ", with an outside control group"},
        ],
        "severity": sev,
    }


async def test_parses_and_orders_high_first():
    reply = json.dumps({"issues": [_issue("low", "a"), _issue("high", "b")]})
    with patch(_PATCH, AsyncMock(return_value=reply)):
        out = await check_criteria(_CONFIG, _CRITERIA)
    assert [i.criterion for i in out.issues] == ["b", "a"]
    assert out.prompt_version
    assert out.model_used


async def test_empty_result_is_valid():
    with patch(_PATCH, AsyncMock(return_value='{"issues": []}')):
        out = await check_criteria(_CONFIG, _CRITERIA)
    assert out.issues == []


async def test_caps_issues_and_options():
    many = [_issue("low", f"c{i}") for i in range(MAX_ISSUES + 3)]
    many[0]["options"] = many[0]["options"] + [{"label": "x", "rewrite": "y"}] * 3
    with patch(_PATCH, AsyncMock(return_value=json.dumps({"issues": many}))):
        out = await check_criteria(_CONFIG, _CRITERIA)
    assert len(out.issues) == MAX_ISSUES
    assert len(out.issues[0].options) == 3


async def test_malformed_reply_is_retried_once():
    mock = AsyncMock(side_effect=["not json at all", json.dumps({"issues": [_issue()]})])
    with patch(_PATCH, mock):
        out = await check_criteria(_CONFIG, _CRITERIA)
    assert mock.await_count == 2
    assert len(out.issues) == 1


async def test_two_malformed_replies_raise():
    mock = AsyncMock(return_value="nope")
    with patch(_PATCH, mock), pytest.raises(ValueError):
        await check_criteria(_CONFIG, _CRITERIA)
    assert mock.await_count == 2


async def test_issue_with_one_option_is_malformed():
    bad = _issue()
    bad["options"] = bad["options"][:1]
    mock = AsyncMock(side_effect=[json.dumps({"issues": [bad]}), '{"issues": []}'])
    with patch(_PATCH, mock):
        out = await check_criteria(_CONFIG, _CRITERIA)
    assert out.issues == [] and mock.await_count == 2


def test_prompt_includes_criteria_and_at_most_five_samples_with_abstracts():
    samples = [SampleArticle(title=f"T{i}", abstract=f"A{i}") for i in range(8)]
    samples.append(SampleArticle(title="no abstract"))
    p = build_check_prompt(_CRITERIA, samples)
    assert "comparative observational study" in p and "Animal study" in p
    assert "T4" in p and "T5" not in p and "no abstract" not in p
    assert "SAMPLE RECORDS" not in build_check_prompt(_CRITERIA)

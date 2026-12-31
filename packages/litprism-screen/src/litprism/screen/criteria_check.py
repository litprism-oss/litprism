"""Criteria check: one LLM call that finds unclear wording in the criteria before screening."""

import asyncio
from typing import Literal

from litprism.screen.criteria import Criteria
from litprism.screen.grounding import _extract_json
from litprism.screen.llm import LLMConfig, call_budget, call_llm
from litprism.screen.llm import from_env as _llm_from_env
from litprism.screen.screener import model_name
from pydantic import BaseModel, Field, ValidationError, field_validator

# Bump whenever _TEMPLATE changes; stored with each stored check.
CRITERIA_CHECK_PROMPT_VERSION = "1"

MAX_ISSUES = 6
MAX_SAMPLES = 5
_MAX_ATTEMPTS = 2  # a reply that isn't parseable JSON is asked for once more
_ABSTRACT_CHARS = 1200

IssueKind = Literal[
    "ambiguous", "overlapping", "contradictory", "not_checkable_from_abstract", "missing_definition"
]


class CriteriaOption(BaseModel):
    label: str  # short answer, e.g. "Yes, count it"
    rewrite: str  # the criterion rewritten to say that answer clearly


class CriteriaIssue(BaseModel):
    criterion: str
    kind: IssueKind
    question: str
    options: list[CriteriaOption] = Field(min_length=2)
    severity: Literal["high", "low"] = "low"

    @field_validator("options")
    @classmethod
    def _at_most_three(cls, v: list[CriteriaOption]) -> list[CriteriaOption]:
        return v[:3]


class CriteriaCheck(BaseModel):
    issues: list[CriteriaIssue]
    model_used: str
    prompt_version: str = CRITERIA_CHECK_PROMPT_VERSION


class _Reply(BaseModel):
    issues: list[CriteriaIssue] = []


class SampleArticle(BaseModel):
    title: str
    abstract: str | None = None


_TEMPLATE = """\
You are helping a researcher tidy the eligibility criteria of a systematic review BEFORE
records are screened by an AI that reads titles and abstracts only.

INCLUSION CRITERIA:
{inclusion}

EXCLUSION CRITERIA:
{exclusion}
{samples}
Find criteria that a careful reader (or an AI) could interpret in more than one way and that
would likely change which studies are included. Look for these kinds of problems:
  "ambiguous"                   - wording with two plausible readings
  "overlapping"                 - two criteria that cover the same ground or conflict at the edges
  "contradictory"               - criteria that cannot both be satisfied
  "not_checkable_from_abstract" - needs information an abstract rarely contains
  "missing_definition"          - a key term (population, outcome, design) is not defined

For each problem give:
  "criterion": the exact criterion text, copied unchanged
  "kind": one of the kinds above
  "question": a plain-language question to the researcher that makes the choice concrete
  "options": 2 or 3 short answers; each has "label" (a few words) and "rewrite" (the criterion
             rewritten so it clearly says that answer; keep the rest of the wording)
  "severity": "high" if it is likely to change decisions, otherwise "low"

Report at most {max_issues} problems, the most important first. Do not invent problems:
if the criteria are clear, return an empty list. Do not comment on spelling or style.

Return ONLY valid JSON, no other text:
{{"issues": [{{"criterion": "...", "kind": "ambiguous", "question": "...",
  "options": [{{"label": "...", "rewrite": "..."}}], "severity": "high"}}]}}
"""


def _numbered(items: list[str], prefix: str) -> str:
    return "\n".join(f"  {prefix}{i}. {c}" for i, c in enumerate(items, 1)) or "  (none)"


def build_check_prompt(criteria: Criteria, samples: list[SampleArticle] | None = None) -> str:
    shown = [s for s in (samples or []) if s.abstract][:MAX_SAMPLES]
    block = ""
    if shown:
        lines = [
            f"  [{i}] {s.title}\n      {(s.abstract or '')[:_ABSTRACT_CHARS]}"
            for i, s in enumerate(shown, 1)
        ]
        block = (
            "\nSAMPLE RECORDS FROM THIS REVIEW (use them to make each question concrete: "
            "say how the issue would play out on these records):\n" + "\n".join(lines) + "\n"
        )
    return _TEMPLATE.format(
        inclusion=_numbered(criteria.inclusion, "I"),
        exclusion=_numbered(criteria.exclusion, "E"),
        samples=block,
        max_issues=MAX_ISSUES,
    )


def order_issues(issues: list[CriteriaIssue]) -> list[CriteriaIssue]:
    """High severity first (the model's order kept within a severity), at most MAX_ISSUES."""
    return sorted(issues, key=lambda i: i.severity != "high")[:MAX_ISSUES]


async def check_criteria(
    config: LLMConfig | None,
    criteria: Criteria,
    samples: list[SampleArticle] | None = None,
) -> CriteriaCheck:
    """One LLM call (a second only if the reply is not valid JSON). None is a valid result."""
    config = config or _llm_from_env()
    prompt = build_check_prompt(criteria, samples)
    reply: _Reply | None = None
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        raw = await asyncio.wait_for(call_llm(config, prompt), timeout=call_budget(config))
        try:
            reply = _Reply.model_validate_json(_extract_json(raw))
            break
        except (ValueError, ValidationError):
            if attempt == _MAX_ATTEMPTS:
                raise
    assert reply is not None
    return CriteriaCheck(issues=order_issues(reply.issues), model_used=model_name(config))

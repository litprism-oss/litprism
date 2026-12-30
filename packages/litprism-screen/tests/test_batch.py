"""Batch path with fake SDK objects; no network."""

import json
from dataclasses import dataclass
from types import SimpleNamespace

import pytest
from litprism.screen import batch
from litprism.screen.criteria import Criteria
from litprism.screen.llm import GeminiConfig, OllamaConfig, OpenAIConfig

ABSTRACT = "A randomised trial of adults with Wilson disease treated with zinc."
CRITERIA = Criteria(inclusion=["Wilson disease"], exclusion=["Animal study"])
CONFIG = GeminiConfig(api_key="k", model="gemini-3.5-flash-lite")


@dataclass
class A:
    id: str
    title: str
    abstract: str | None


def reply_json(decision_incl="confirmed", excl="refuted"):
    def hit(c, t, a):
        quoted = a != "unassessable"
        return {
            "criterion": c,
            "criterion_type": t,
            "assessment": a,
            "supporting_quote": "Wilson disease" if quoted else None,
            "quote_location": "abstract" if quoted else None,
            "unassessable_reason": None if quoted else "not stated",
        }

    return json.dumps(
        {
            "confidence": 0.9,
            "reasoning": "ok",
            "criteria_hits": [
                hit("Wilson disease", "inclusion", decision_incl),
                hit("Animal study", "exclusion", excl),
            ],
        }
    )


def test_supports_batch_only_gemini():
    assert batch.supports_batch(CONFIG)
    assert not batch.supports_batch(OpenAIConfig(api_key="k"))
    assert not batch.supports_batch(OllamaConfig())


def test_build_requests_skips_no_abstract_and_keeps_order():
    arts = [A("a", "T", ABSTRACT), A("b", "T", None), A("c", "T", ABSTRACT)]
    reqs = batch.build_requests(arts, CRITERIA, "abstract")
    assert [r.key for r in reqs] == ["a|main", "c|main"]
    assert "Wilson disease" in reqs[0].prompt


def test_two_pass_makes_two_requests_per_record():
    reqs = batch.build_requests([A("a", "T", ABSTRACT)], CRITERIA, "abstract", "two-pass")
    assert [r.kind for r in reqs] == ["main", "second"]
    assert reqs[1].seed == reqs[0].seed + 1


def test_escalation_cannot_batch():
    with pytest.raises(ValueError):
        batch.build_requests([], CRITERIA, "abstract", "escalate")


def test_split_by_count_and_size():
    reqs = [batch.BatchRequest(f"{i}|main", str(i), "main", "p") for i in range(2_500)]
    assert [len(j) for j in batch.split_requests(reqs)] == [1000, 1000, 500]
    big = [batch.BatchRequest(f"{i}|main", str(i), "main", "x" * 8_000_000) for i in range(4)]
    assert [len(j) for j in batch.split_requests(big)] == [1, 1, 1, 1]


class FakeBatches:
    def __init__(self, job=None):
        self.created = []
        self.job = job

    def create(self, *, model, src, config):
        self.created.append((model, src, config))
        return SimpleNamespace(name=f"batches/{len(self.created)}")

    def get(self, *, name):
        return self.job

    def cancel(self, *, name):
        self.cancelled = name


def test_submit_creates_jobs_with_keys_and_json_mode():
    client = SimpleNamespace(batches=FakeBatches())
    reqs = [batch.BatchRequest(f"{i}|main", str(i), "main", "p") for i in range(1_001)]
    jobs = batch.submit(CONFIG, reqs, client=client)
    assert [j.name for j in jobs] == ["batches/1", "batches/2"]
    assert len(jobs[0].keys) == 1000 and jobs[1].keys == ["1000|main"]
    model, src, _ = client.batches.created[0]
    assert model == "gemini-3.5-flash-lite"
    assert src[0]["config"]["response_mime_type"] == "application/json"
    assert src[0]["metadata"] == {"key": "0|main"}


def test_submit_rejects_other_providers():
    with pytest.raises(ValueError, match="Gemini"):
        batch.submit(OpenAIConfig(api_key="k"), [], client=object())


def _job(state, items=None, error=None):
    dest = SimpleNamespace(inlined_responses=items) if items is not None else None
    return SimpleNamespace(state=SimpleNamespace(value=state), dest=dest, error=error)


def _item(key, text=None, error=None):
    resp = SimpleNamespace(text=text, candidates=None) if text is not None else None
    err = SimpleNamespace(code=503, message=error) if error else None
    return SimpleNamespace(metadata={"key": key}, response=resp, error=err)


@pytest.mark.parametrize(
    ("raw", "state"),
    [
        ("JOB_STATE_PENDING", "pending"),
        ("JOB_STATE_RUNNING", "running"),
        ("JOB_STATE_FAILED", "failed"),
        ("JOB_STATE_EXPIRED", "expired"),
        ("JOB_STATE_CANCELLED", "cancelled"),
    ],
)
def test_check_maps_states(raw, state):
    status = batch.check(CONFIG, "b/1", [], client=SimpleNamespace(batches=FakeBatches(_job(raw))))
    assert status.state == state and not status.replies


def test_check_reads_replies_and_fills_missing():
    job = _job("JOB_STATE_SUCCEEDED", [_item("a|main", "{}"), _item("b|main", error="overloaded")])
    status = batch.check(
        CONFIG,
        "b/1",
        ["a|main", "b|main", "c|main"],
        client=SimpleNamespace(batches=FakeBatches(job)),
    )
    assert status.final and status.state == "succeeded"
    by = {r.key: r for r in status.replies}
    assert by["a|main"].text == "{}"
    assert "overloaded" in by["b|main"].error
    assert by["c|main"].error


def test_parse_results_and_per_request_errors():
    arts = {"a": A("a", "Wilson disease zinc", ABSTRACT), "b": A("b", "T", ABSTRACT)}
    replies = [
        batch.BatchReply("a|main", text=reply_json()),
        batch.BatchReply("b|main", error="503 overloaded"),
    ]
    results, errors = batch.parse(CONFIG, replies, arts, CRITERIA, "abstract")
    assert [r.article_id for r in results] == ["a"]
    assert results[0].decision == "include"
    assert results[0].model_used == "gemini-3.5-flash-lite"
    assert [e.article_id for e in errors] == ["b"]
    assert "503" in str(errors[0].cause)


def test_parse_unparsable_reply_is_an_error_not_a_crash():
    arts = {"a": A("a", "T", ABSTRACT)}
    results, errors = batch.parse(
        CONFIG, [batch.BatchReply("a|main", text="not json")], arts, CRITERIA, "abstract"
    )
    assert not results and len(errors) == 1


def test_parse_matches_live_decision():
    arts = {"a": A("a", "T", ABSTRACT)}
    results, _ = batch.parse(
        CONFIG,
        [batch.BatchReply("a|main", text=reply_json("confirmed", "refuted"))],
        arts,
        CRITERIA,
        "abstract",
    )
    assert results[0].decision == "include"


def test_two_pass_disagreement_is_uncertain_and_missing_second_is_error():
    arts = {"a": A("a", "T", ABSTRACT)}
    agree = [
        batch.BatchReply("a|main", text=reply_json()),
        batch.BatchReply("a|second", text=reply_json("refuted")),
    ]
    results, errors = batch.parse(CONFIG, agree, arts, CRITERIA, "abstract", "two-pass")
    assert results[0].decision == "uncertain" and not errors
    results, errors = batch.parse(CONFIG, agree[:1], arts, CRITERIA, "abstract", "two-pass")
    assert not results and len(errors) == 1


def test_no_abstract_result():
    r = batch.no_abstract_result(CONFIG, A("x", "T", None), "abstract")
    assert r.decision == "uncertain" and r.confidence == 0.0

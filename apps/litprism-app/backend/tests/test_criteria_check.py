"""Criteria check routes: fake LLM, stored per criteria version, quota and benchmark paths."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from db.models import Article
from litprism.screen.criteria_check import CriteriaCheck, CriteriaIssue, CriteriaOption
from litprism.screen.llm import DailyQuotaExceeded
from services.benchmarks import seed_datasets

_PATCH = "services.criteria_check.check_criteria"


def _check(n: int = 2) -> CriteriaCheck:
    issues = [
        CriteriaIssue(
            criterion=f"criterion {i}",
            kind="ambiguous",
            question="Does a single cohort count?",
            options=[
                CriteriaOption(label="Yes", rewrite="criterion, incl. one cohort"),
                CriteriaOption(label="No", rewrite="criterion, outside control only"),
            ],
            severity="high",
        )
        for i in range(n)
    ]
    return CriteriaCheck(issues=issues, model_used="fake-model", prompt_version="1")


async def test_check_stores_and_get_returns_it(client, project_id, criteria_id, db):
    db.add(Article(project_id=project_id, title="T", abstract="A", source="x"))
    db.add(Article(project_id=project_id, title="No abs", abstract=None, source="x"))
    await db.commit()
    mock = AsyncMock(return_value=_check())
    with patch(_PATCH, mock):
        resp = await client.post(f"/projects/{project_id}/criteria/check")
    assert resp.status_code == 201
    body = resp.json()
    assert body["criteria_id"] == criteria_id
    assert len(body["issues"]) == 2 and body["model_used"] == "fake-model"
    samples = mock.await_args.args[2]
    assert [s.title for s in samples] == ["T"]  # only records with an abstract

    got = await client.get(f"/projects/{project_id}/criteria/check")
    assert got.status_code == 200
    assert got.json()["id"] == body["id"]


async def test_get_is_404_without_a_check(client, project_id, criteria_id):
    assert (await client.get(f"/projects/{project_id}/criteria/check")).status_code == 404


async def test_new_criteria_version_has_no_check(client, project_id, criteria_id):
    with patch(_PATCH, AsyncMock(return_value=_check())):
        await client.post(f"/projects/{project_id}/criteria/check")
    await client.post(
        f"/projects/{project_id}/criteria", json={"inclusion": ["Reworded"], "exclusion": []}
    )
    assert (await client.get(f"/projects/{project_id}/criteria/check")).status_code == 404


async def test_check_needs_saved_criteria(client, project_id):
    resp = await client.post(f"/projects/{project_id}/criteria/check")
    assert resp.status_code == 422


async def test_daily_limit_is_a_plain_429(client, project_id, criteria_id):
    exc = DailyQuotaExceeded(datetime.now(UTC) + timedelta(hours=3))
    with patch(_PATCH, AsyncMock(side_effect=exc)):
        resp = await client.post(f"/projects/{project_id}/criteria/check")
    assert resp.status_code == 429
    assert resp.json()["detail"].startswith("The AI's daily limit is reached; try again after ")


async def test_model_failure_is_a_plain_502(client, project_id, criteria_id):
    with patch(_PATCH, AsyncMock(side_effect=ValueError("bad json"))):
        resp = await client.post(f"/projects/{project_id}/criteria/check")
    assert resp.status_code == 502
    assert "bad json" not in resp.text


@pytest.mark.parametrize("n", [0])
async def test_no_issues_is_stored_too(client, project_id, criteria_id, n):
    with patch(_PATCH, AsyncMock(return_value=_check(n))):
        resp = await client.post(f"/projects/{project_id}/criteria/check")
    assert resp.status_code == 201 and resp.json()["issues"] == []


async def test_benchmark_check_is_read_only(client, db):
    await seed_datasets(db)
    slug = (await client.get("/benchmarks")).json()[0]["slug"]
    with patch(_PATCH, AsyncMock(return_value=_check(1))) as mock:
        resp = await client.post(f"/benchmarks/{slug}/criteria-check")
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] is None and len(body["issues"]) == 1
    criteria = mock.await_args.args[1]
    assert criteria.inclusion
    assert (await client.post("/benchmarks/nope/criteria-check")).status_code == 404


async def test_benchmark_check_with_a_body_checks_the_body(client, db):
    await seed_datasets(db)
    slug = (await client.get("/benchmarks")).json()[0]["slug"]
    body = {"inclusion": ["Reworded I1"], "exclusion": ["Reworded E1"]}
    with patch(_PATCH, AsyncMock(return_value=_check(1))) as mock:
        resp = await client.post(f"/benchmarks/{slug}/criteria-check", json=body)
    assert resp.status_code == 200
    criteria = mock.await_args.args[1]
    assert criteria.inclusion == ["Reworded I1"] and criteria.exclusion == ["Reworded E1"]
    bad = await client.post(
        f"/benchmarks/{slug}/criteria-check", json={"inclusion": [], "exclusion": []}
    )
    assert bad.status_code == 422

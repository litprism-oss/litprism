from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest
from db.models import Article
from litprism.screen import ScreeningResult as ScreenResult
from litprism.screen.models import CriteriaHit
from services.calibration import cohens_kappa, kappa_band


def _result(article_id: str, decision: str, hits=None) -> ScreenResult:
    return ScreenResult(
        article_id=article_id,
        decision=decision,
        confidence=0.9,
        reasoning="because",
        criteria_hits=hits or [],
        stage="abstract",
        model_used="m",
        llm_provider="openai",
        screened_at=datetime.now(UTC),
    )


@pytest.fixture
def model_says():
    """Decision per article title; default include. Patches the Screener the route builds."""
    decisions: dict[str, str] = {}
    hits: list[CriteriaHit] = []

    async def _batch(articles, criteria, stage="abstract"):
        return [_result(a.id, decisions.get(a.title, "include"), hits) for a in articles], []

    screener = AsyncMock()
    screener.ascreen_batch = _batch
    with patch("api.calibration.Screener") as m:
        m.from_env.return_value = screener
        yield decisions, hits


@pytest.fixture
async def articles(db, project_id):
    for i in range(12):
        db.add(
            Article(
                project_id=project_id, title=f"Article {i}", abstract=f"Abstract {i}", source="x"
            )
        )
    db.add(Article(project_id=project_id, title="No abstract", abstract=None, source="x"))
    await db.commit()


def test_kappa_known_tables():
    assert cohens_kappa([(True, True)] * 5 + [(False, False)] * 5) == 1.0
    # 20 / 5 / 10 / 15 table (classic example): po = 0.7, pe = 0.5 → kappa 0.4
    pairs = [(True, True)] * 20 + [(True, False)] * 5 + [(False, True)] * 10 + [(False, False)] * 15
    assert cohens_kappa(pairs) == pytest.approx(0.4)
    assert cohens_kappa([(True, False)] * 4 + [(False, True)] * 4) == pytest.approx(-1.0)
    assert cohens_kappa([(True, True)] * 3) == 1.0
    assert cohens_kappa([]) is None


def test_kappa_bands():
    assert [kappa_band(k) for k in (0.1, 0.4, 0.59, 0.6, 0.79, 0.8, 0.95)] == [
        "poor",
        "moderate",
        "moderate",
        "good",
        "good",
        "very good",
        "very good",
    ]


async def test_model_fields_hidden_until_decided(
    client, project_id, criteria_id, articles, model_says
):
    resp = await client.post(f"/projects/{project_id}/calibration", json={"sample_size": 5})
    assert resp.status_code == 201
    body = resp.json()
    assert len(body["items"]) == 5
    assert body["summary"] is None
    for it in body["items"]:
        assert it["model_decision"] is None and it["model_reasoning"] is None
        assert it["criteria_hits"] is None and it["agrees"] is None
    item = body["items"][0]
    r = await client.post(
        f"/projects/{project_id}/calibration/{body['id']}/items/{item['id']}",
        json={"decision": "exclude"},
    )
    assert r.status_code == 200
    assert r.json()["model_decision"] == "include"
    assert r.json()["agrees"] is False
    again = (await client.get(f"/projects/{project_id}/calibration/{body['id']}")).json()
    revealed = [i for i in again["items"] if i["model_decision"] is not None]
    assert [i["id"] for i in revealed] == [item["id"]]


async def test_cannot_change_a_decision(client, project_id, criteria_id, articles, model_says):
    body = (await client.post(f"/projects/{project_id}/calibration", json={})).json()
    url = f"/projects/{project_id}/calibration/{body['id']}/items/{body['items'][0]['id']}"
    assert (await client.post(url, json={"decision": "include"})).status_code == 200
    assert (await client.post(url, json={"decision": "exclude"})).status_code == 409


async def test_complete_round_has_summary_and_activity(
    client, project_id, criteria_id, articles, model_says
):
    decisions, hits = model_says
    hits.append(
        CriteriaHit(
            criterion="Adult participants ≥18",
            criterion_type="inclusion",
            assessment="refuted",
            supporting_quote="a cohort study",
        )
    )
    body = (
        await client.post(f"/projects/{project_id}/calibration", json={"sample_size": 4})
    ).json()
    calls = ["include", "include", "exclude", "unsure"]  # model says include for all
    for it, call in zip(body["items"], calls, strict=True):
        await client.post(
            f"/projects/{project_id}/calibration/{body['id']}/items/{it['id']}",
            json={"decision": call},
        )
    detail = (await client.get(f"/projects/{project_id}/calibration/{body['id']}")).json()
    assert detail["status"] == "complete"
    s = detail["summary"]
    assert (s["total"], s["agreement"], s["disagreements"]) == (4, 3, 1)
    assert s["kappa_band"] is not None
    assert s["disagreement_criteria"][0]["count"] == 1
    assert s["disagreement_criteria"][0]["text"] == "Adult participants ≥18"
    assert s["disagreement_criteria"][0]["criterion_id"].startswith("I")
    rounds = (await client.get(f"/projects/{project_id}/calibration")).json()
    assert rounds[0]["decided"] == 4 and rounds[0]["status"] == "complete"
    events = (await client.get(f"/projects/{project_id}/activity?kind=runs")).json()["items"]
    kinds = {e["kind"] for e in events}
    assert {"calibration.started", "calibration.completed"} <= kinds


async def test_no_article_reused_across_rounds(
    client, project_id, criteria_id, articles, model_says
):
    seen: set[str] = set()
    for _ in range(2):
        body = (
            await client.post(f"/projects/{project_id}/calibration", json={"sample_size": 6})
        ).json()
        ids = {i["article_id"] for i in body["items"]}
        assert len(ids) == 6 and not (ids & seen)
        seen |= ids
    # 12 articles with abstracts are now used up; the one without is never eligible
    resp = await client.post(f"/projects/{project_id}/calibration", json={"sample_size": 6})
    assert resp.status_code == 422


async def test_needs_criteria(client, project_id, articles, model_says):
    resp = await client.post(f"/projects/{project_id}/calibration", json={})
    assert resp.status_code == 422


async def test_sample_size_limits(client, project_id, criteria_id, articles, model_says):
    assert (
        await client.post(f"/projects/{project_id}/calibration", json={"sample_size": 21})
    ).status_code == 422


async def test_stranger_gets_404_and_guest_403(client, other_client, guest_client, project_id):
    r = await other_client.get(f"/projects/{project_id}/calibration")
    assert r.status_code == 404 and r.json()["detail"] == "Project not found"
    gp = (await guest_client.post("/projects", json={"name": "G", "review_type": "rapid"})).json()[
        "id"
    ]
    assert (await guest_client.post(f"/projects/{gp}/calibration", json={})).status_code == 403


async def test_failed_model_calls_are_errors_and_left_out_of_kappa(
    client, project_id, criteria_id, articles
):
    from types import SimpleNamespace

    async def _batch(arts, criteria, stage="abstract"):
        ok = [_result(a.id, "include") for a in arts[3:]]
        bad = [SimpleNamespace(article_id=a.id, cause="timeout") for a in arts[:3]]
        return ok, bad

    screener = AsyncMock()
    screener.ascreen_batch = _batch
    with patch("api.calibration.Screener") as m:
        m.from_env.return_value = screener
        body = (
            await client.post(f"/projects/{project_id}/calibration", json={"sample_size": 10})
        ).json()

    assert len(body["items"]) == 10
    for n, it in enumerate(body["items"]):
        # 7 successful items: user includes 5 and excludes 2; the 3 errors get "include".
        decision = "exclude" if n in (3, 4) else "include"
        r = await client.post(
            f"/projects/{project_id}/calibration/{body['id']}/items/{it['id']}",
            json={"decision": decision},
        )
        assert r.status_code == 200
        out = r.json()
        if n < 3:
            assert out["model_decision"] == "error"
            assert out["agrees"] is None

    detail = (await client.get(f"/projects/{project_id}/calibration/{body['id']}")).json()
    s = detail["summary"]
    assert (s["total"], s["errors"], s["agreement"], s["disagreements"]) == (7, 3, 5, 2)
    expected = cohens_kappa([(True, True)] * 5 + [(False, True)] * 2)
    assert s["kappa"] == pytest.approx(round(expected, 3))
    assert detail["kappa"] == pytest.approx(expected)


def test_error_is_not_include_like():
    from services.calibration import INCLUDE_LIKE

    assert "error" not in INCLUDE_LIKE


def test_review_type_import_only_in_screening_api():
    from pathlib import Path

    src = (Path(__file__).parent.parent / "api" / "calibration.py").read_text()
    assert "litprism.screen.models" not in src

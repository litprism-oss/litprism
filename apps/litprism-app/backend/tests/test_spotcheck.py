"""Session 18.5: spot-check of model exclusions."""

import uuid
from datetime import UTC, datetime

import pytest
from db.models import ActivityEvent, Article, ScreeningResult, ScreeningRun
from services import spotcheck as sc
from sqlalchemy import select
from tasks.screening import _assign_spotcheck


@pytest.mark.parametrize(
    ("n", "rate", "minimum", "expected"),
    [
        (1000, 0.10, 50, 100),  # rate wins
        (200, 0.10, 50, 50),  # minimum wins
        (30, 0.10, 50, 30),  # never more than the excludes there are
        (400, 0.05, 25, 25),
        (0, 0.10, 50, 0),
        (100, 0, 50, 0),  # off
        (100, None, None, 0),
    ],
)
def test_sample_size(n, rate, minimum, expected):
    assert sc.sample_size(n, rate, minimum) == expected


def test_defaults_by_review_type():
    assert sc.default_settings("systematic") == (0.10, 50)
    assert sc.default_settings("scoping") == (0.05, 25)
    for off in ("rapid", "literature", "state_of_art"):
        assert sc.default_settings(off) is None


def test_sample_is_reproducible_and_order_independent():
    ids = [f"a{i}" for i in range(200)]
    a = sc.select_sample("run-1", ids, 0.1, 5)
    b = sc.select_sample("run-1", list(reversed(ids)), 0.1, 5)
    c = sc.select_sample("run-2", ids, 0.1, 5)
    assert a == b and len(a) == 20 and len(set(a)) == 20
    assert a != c


def test_wilson_interval_values():
    low, high = sc.wilson_interval(2, 20)
    assert low == pytest.approx(0.0279, abs=1e-3)
    assert high == pytest.approx(0.3010, abs=1e-3)
    low, high = sc.wilson_interval(0, 50)
    assert low == 0.0 and high == pytest.approx(0.0713, abs=1e-3)
    assert sc.wilson_interval(0, 0) is None


def test_advice_threshold():
    assert sc.advice(20, 1) == "expand_sample"  # exactly 5 %
    assert sc.advice(20, 0) is None
    assert sc.advice(19, 19) is None  # too few checked
    assert sc.advice(100, 4) is None


async def _run(db, project_id, criteria_id, *, rate=0.5, minimum=0, stage="abstract"):
    run = ScreeningRun(
        id=str(uuid.uuid4()),
        project_id=project_id,
        criteria_id=criteria_id,
        stage=stage,
        status="completed",
        total_articles=0,
        screened_count=0,
        error_count=0,
        chunk_size=50,
        spotcheck_rate=rate,
        spotcheck_min=minimum,
        created_at=datetime.now(UTC),
    )
    db.add(run)
    await db.commit()
    return run


async def _result(db, project_id, criteria_id, run, decision, **kw):
    article = Article(
        id=str(uuid.uuid4()), project_id=project_id, title="Some article", source="pubmed"
    )
    db.add(article)
    await db.flush()
    db.add(
        ScreeningResult(
            id=str(uuid.uuid4()),
            article_id=article.id,
            project_id=project_id,
            criteria_id=criteria_id,
            screening_run_id=run.id,
            stage="abstract",
            decision=decision,
            confidence=0.9,
            reasoning="r",
            criteria_hits=[],
            model_used="m",
            llm_provider="openai",
            screened_at=datetime.now(UTC),
            **kw,
        )
    )
    await db.commit()
    return article


async def test_only_model_excludes_are_sampled_and_draw_is_idempotent(db, project_id, criteria_id):
    run = await _run(db, project_id, criteria_id, rate=1.0)
    ex = [await _result(db, project_id, criteria_id, run, "exclude") for _ in range(4)]
    inc = await _result(db, project_id, criteria_id, run, "include")
    unc = await _result(db, project_id, criteria_id, run, "uncertain")
    human = await _result(
        db, project_id, criteria_id, run, "exclude", human_override=True, human_decision="include"
    )
    await _assign_spotcheck(db, run)
    rows = (await db.scalars(select(ScreeningResult).where(ScreeningResult.spotcheck))).all()
    assert {r.article_id for r in rows} == {a.id for a in ex}
    assert not {inc.id, unc.id, human.id} & {r.article_id for r in rows}
    await _assign_spotcheck(db, run)  # re-dispatch: nothing changes
    assert (
        len((await db.scalars(select(ScreeningResult).where(ScreeningResult.spotcheck))).all()) == 4
    )


async def test_no_sample_when_off_or_fulltext(db, project_id, criteria_id):
    off = await _run(db, project_id, criteria_id, rate=0)
    await _result(db, project_id, criteria_id, off, "exclude")
    ft = await _run(db, project_id, criteria_id, rate=1.0, stage="fulltext")
    await _result(db, project_id, criteria_id, ft, "exclude")
    await _assign_spotcheck(db, off)
    await _assign_spotcheck(db, ft)
    assert (await db.scalars(select(ScreeningResult).where(ScreeningResult.spotcheck))).all() == []


async def _sampled(db, project_id, criteria_id, n=3):
    run = await _run(db, project_id, criteria_id, rate=1.0)
    arts = [await _result(db, project_id, criteria_id, run, "exclude") for _ in range(n)]
    await _assign_spotcheck(db, run)
    return run, arts


async def test_confirm_keeps_exclude_and_logs(client, db, project_id, criteria_id):
    _, arts = await _sampled(db, project_id, criteria_id)
    url = f"/projects/{project_id}/screening/{arts[0].id}/spotcheck"
    r = await client.post(url, json={"verdict": "confirmed"})
    assert r.status_code == 200
    body = r.json()
    assert body["spotcheck_verdict"] == "confirmed" and body["decision"] == "exclude"
    assert body["human_override"] is False
    kinds = [e.kind for e in (await db.scalars(select(ActivityEvent))).all()]
    assert "spotcheck.confirmed" in kinds
    again = await client.post(url, json={"verdict": "confirmed"})
    assert again.status_code == 409


async def test_overturn_applies_override_and_event(client, db, project_id, criteria_id):
    _, arts = await _sampled(db, project_id, criteria_id)
    r = await client.post(
        f"/projects/{project_id}/screening/{arts[0].id}/spotcheck",
        json={"verdict": "overturned", "note": "relevant"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["decision"] == "include" and body["human_override"] is True
    assert body["spotcheck_verdict"] == "overturned" and body["human_note"] == "relevant"
    ev = (
        await db.scalars(select(ActivityEvent).where(ActivityEvent.kind == "decision.overridden"))
    ).all()
    assert ev[-1].detail["spotcheck"] is True and ev[-1].detail["to"] == "include"


async def test_verdict_rejects_unsampled_and_bad_decision(client, db, project_id, criteria_id):
    run, arts = await _sampled(db, project_id, criteria_id, n=1)
    other = await _result(db, project_id, criteria_id, run, "exclude")  # drawn after the sample
    r = await client.post(
        f"/projects/{project_id}/screening/{other.id}/spotcheck", json={"verdict": "confirmed"}
    )
    assert r.status_code == 404
    bad = await client.post(
        f"/projects/{project_id}/screening/{arts[0].id}/spotcheck",
        json={"verdict": "overturned", "decision": "exclude"},
    )
    assert bad.status_code == 422


async def test_results_filter_and_summary(client, db, project_id, criteria_id):
    run, arts = await _sampled(db, project_id, criteria_id, n=4)
    base = f"/projects/{project_id}/screening"
    await client.post(f"{base}/{arts[0].id}/spotcheck", json={"verdict": "confirmed"})
    await client.post(f"{base}/{arts[1].id}/spotcheck", json={"verdict": "overturned"})

    pending = (await client.get(f"{base}/results?spotcheck=pending")).json()
    done = (await client.get(f"{base}/results?spotcheck=done")).json()
    assert pending["total"] == 2 and done["total"] == 2

    s = (await client.get(f"{base}/spotcheck-summary")).json()
    assert s["enabled"] and s["run_id"] == run.id
    assert (s["sample_size"], s["checked"], s["confirmed"], s["overturned"]) == (4, 2, 1, 1)
    assert s["estimated_miss_rate"] == 0.5
    assert 0 < s["ci_low"] < 0.5 < s["ci_high"] < 1
    assert s["advice"] is None  # fewer than 20 checked


async def test_summary_disabled_without_spotcheck(client, project_id):
    s = (await client.get(f"/projects/{project_id}/screening/spotcheck-summary")).json()
    assert s["enabled"] is False and s["sample_size"] == 0


async def test_run_defaults_by_review_type_and_override(client, db, project_id, criteria_id):
    from unittest.mock import patch

    with patch("api.screening.screen_coordinator"):
        r = await client.post(f"/projects/{project_id}/screening/run", json={})
        assert r.status_code == 202
        run = r.json()
        proj = (await client.get(f"/projects/{project_id}")).json()
    expected = {"systematic": (0.1, 50), "scoping": (0.05, 25)}.get(proj["review_type"], (0.0, 0))
    assert (run["spotcheck_rate"], run["spotcheck_min"]) == expected

    await db.delete(await db.get(ScreeningRun, run["id"]))
    await db.commit()
    with patch("api.screening.screen_coordinator"):
        r = await client.post(
            f"/projects/{project_id}/screening/run",
            json={"spotcheck_rate": 0.2, "spotcheck_min": 50},
        )
    assert (r.json()["spotcheck_rate"], r.json()["spotcheck_min"]) == (0.2, 50)

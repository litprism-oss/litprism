"""Full-text candidates: one rule (effective abstract decision include or uncertain)."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

from db.models import Article, ScreeningResult
from services.fulltext import retrieve_fulltext_for_project
from services.screening import get_fulltext_eligible_articles


async def _article(db, project_id, name, status="retrieved"):
    a = Article(
        id=str(uuid.uuid4()),
        project_id=project_id,
        title=name,
        source="pubmed",
        fulltext_status=status,
    )
    db.add(a)
    await db.flush()
    return a


def _res(article, project_id, criteria_id, stage, decision, **kw):
    return ScreeningResult(
        id=str(uuid.uuid4()),
        article_id=article.id,
        project_id=project_id,
        criteria_id=criteria_id,
        stage=stage,
        decision=decision,
        confidence=0.9,
        reasoning="r",
        criteria_hits=[],
        model_used="m",
        llm_provider="openai",
        screened_at=datetime.now(UTC),
        **kw,
    )


async def _seed(db, project_id, criteria_id, new_criteria_id=None):
    """include, uncertain, uncertain→exclude, exclude→include, error, stale."""
    names = {}
    for name, decision, extra in (
        ("include", "include", {}),
        ("uncertain", "uncertain", {}),
        ("unc_to_exclude", "uncertain", {"human_override": True, "human_decision": "exclude"}),
        ("exc_to_include", "exclude", {"human_override": True, "human_decision": "include"}),
        ("error", "error", {}),
    ):
        a = await _article(db, project_id, name)
        db.add(_res(a, project_id, criteria_id, "abstract", decision, **extra))
        names[name] = a
    await db.commit()
    return names


async def test_candidates_use_effective_decision_and_skip_errors(db, project_id, criteria_id):
    names = await _seed(db, project_id, criteria_id)

    got = await get_fulltext_eligible_articles(project_id, db)

    assert {a.id for a in got} == {
        names["include"].id,
        names["uncertain"].id,
        names["exc_to_include"].id,
    }


async def test_candidates_ignore_results_of_stale_criteria(client, db, project_id, criteria_id):
    await _seed(db, project_id, criteria_id)
    resp = await client.post(
        f"/projects/{project_id}/criteria", json={"inclusion": ["New"], "exclusion": []}
    )
    assert resp.status_code in (200, 201)

    assert await get_fulltext_eligible_articles(project_id, db) == []
    elig = (await client.get(f"/projects/{project_id}/screening/fulltext-eligibility")).json()
    assert elig["candidates_total"] == 0
    prisma = (await client.get(f"/projects/{project_id}/prisma-counts")).json()
    assert prisma["reports_sought"] == 0


async def test_eligibility_endpoint_counts_candidates_once(client, db, project_id, criteria_id):
    names = await _seed(db, project_id, criteria_id)
    # Duplicate abstract result for the same article must not double count.
    db.add(_res(names["include"], project_id, criteria_id, "abstract", "include"))
    names["uncertain"].fulltext_status = "unavailable"
    await db.commit()

    elig = (await client.get(f"/projects/{project_id}/screening/fulltext-eligibility")).json()

    assert elig == {
        "eligible": 2,
        "candidates_total": 3,
        "retrieved": 2,
        "unavailable": 1,
        "assessed": 0,
    }


async def test_prisma_reports_sought_adds_up(client, db, project_id, criteria_id):
    names = await _seed(db, project_id, criteria_id)
    names["uncertain"].fulltext_status = "not_retrievable"
    db.add(_res(names["include"], project_id, criteria_id, "fulltext", "include"))
    await db.commit()

    p = (await client.get(f"/projects/{project_id}/prisma-counts")).json()

    assert p["reports_sought"] == 3  # include, uncertain, exc_to_include
    assert p["reports_not_retrieved"] == 1
    assert p["fulltext_assessed"] == 1
    assert p["abstract_passed_no_fulltext"] == 1  # exc_to_include
    assert p["studies_included"] == 1
    assert (
        p["reports_sought"]
        == p["fulltext_assessed"] + p["reports_not_retrieved"] + p["abstract_passed_no_fulltext"]
    )
    readiness = {
        i["key"]: i for i in (await client.get(f"/projects/{project_id}/report-readiness")).json()
    }
    assert readiness["fulltext_decided"]["ok"] is False


async def test_retrieval_only_fetches_candidates(db, project_id, criteria_id):
    names = await _seed(db, project_id, criteria_id)
    for a in names.values():
        a.fulltext_status = None
    await db.commit()

    with (
        patch("services.fulltext._retrieve_one", AsyncMock(return_value=("text", "pmc"))) as fetch,
        patch("services.fulltext.asyncio.sleep", AsyncMock()),
    ):
        await retrieve_fulltext_for_project(project_id, db)

    fetched = {c.args[0].id for c in fetch.call_args_list}
    assert fetched == {
        names["include"].id,
        names["uncertain"].id,
        names["exc_to_include"].id,
    }


async def test_results_list_can_filter_to_fulltext_candidates(client, db, project_id, criteria_id):
    names = await _seed(db, project_id, criteria_id)

    resp = await client.get(f"/projects/{project_id}/screening/results?fulltext_candidate=true")

    assert resp.status_code == 200
    assert {a["id"] for a in resp.json()["items"]} == {
        names["include"].id,
        names["uncertain"].id,
        names["exc_to_include"].id,
    }
    everything = await client.get(f"/projects/{project_id}/screening/results")
    assert everything.json()["total"] == 5


async def test_fulltext_status_counts_only_candidates(client, db, project_id, criteria_id):
    names = await _seed(db, project_id, criteria_id)
    for a in names.values():
        a.fulltext_status = None
    names["include"].fulltext_status = "retrieved"
    await db.commit()

    s = (await client.get(f"/projects/{project_id}/fulltext/status")).json()

    assert (s["total"], s["retrieved"], s["not_attempted"]) == (3, 1, 2)

"""Session 18.2: full-text exclusion reasons, not-retrievable, PRISMA counts, docx."""

import io
import uuid
from datetime import UTC, datetime

import pytest
from db.models import ActivityEvent, Article, ScreeningResult
from docx import Document
from services.exclusion import suggest_reason
from sqlalchemy import select


def _hit(criterion, ctype="inclusion", assessment="refuted"):
    return {
        "criterion": criterion,
        "criterion_type": ctype,
        "assessment": assessment,
        "supporting_quote": "q",
        "quote_location": "section",
        "unassessable_reason": None,
    }


@pytest.mark.parametrize(
    ("hits", "expected"),
    [
        ([_hit("Adult patients with heart failure")], "wrong_population"),
        ([_hit("Placebo or active control")], "wrong_comparator"),
        ([_hit("Primary outcome is mortality")], "wrong_outcome"),
        ([_hit("Randomised controlled trial")], "wrong_comparator"),  # "control" matches first
        ([_hit("RCT design")], "wrong_study_design"),
        ([_hit("Not an editorial or letter", "exclusion", "confirmed")], "wrong_publication_type"),
        ([_hit("Something unusual")], "other"),
        ([_hit("Adults", assessment="confirmed")], None),  # met inclusion: nothing unmet
        ([], None),
        (None, None),
    ],
)
def test_suggest_reason(hits, expected):
    assert suggest_reason(hits) == expected


async def _ft_article(db, project_id, criteria_id, *, decision="exclude", status="retrieved", **kw):
    article = Article(
        id=str(uuid.uuid4()),
        project_id=project_id,
        title="Full text article",
        source="pubmed",
        fulltext_status=status,
    )
    db.add(article)
    await db.flush()
    for stage, dec in (("abstract", "uncertain"), ("fulltext", decision)):
        db.add(
            ScreeningResult(
                id=str(uuid.uuid4()),
                article_id=article.id,
                project_id=project_id,
                criteria_id=criteria_id,
                stage=stage,
                decision=dec,
                confidence=0.9,
                reasoning="r",
                criteria_hits=[_hit("Adult patients")] if stage == "fulltext" else [],
                model_used="m",
                llm_provider="openai",
                screened_at=datetime.now(UTC),
                **(kw if stage == "fulltext" else {}),
            )
        )
    await db.commit()
    return article


async def test_fulltext_exclude_without_reason_is_422(client, db, project_id, criteria_id):
    a = await _ft_article(db, project_id, criteria_id, decision="include")
    resp = await client.post(
        f"/projects/{project_id}/screening/{a.id}/override",
        json={"decision": "exclude", "stage": "fulltext"},
    )
    assert resp.status_code == 422


async def test_fulltext_exclude_with_reason_saves_and_suggests(client, db, project_id, criteria_id):
    a = await _ft_article(db, project_id, criteria_id, decision="include")
    resp = await client.post(
        f"/projects/{project_id}/screening/{a.id}/override",
        json={
            "decision": "exclude",
            "exclusion_reason": "wrong_outcome",
            "note": "n",
            "stage": "fulltext",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["exclusion_reason"] == "wrong_outcome"
    assert body["suggested_reason"] == "wrong_population"  # model hint stays separate
    ev = (
        await db.scalars(select(ActivityEvent).where(ActivityEvent.kind == "decision.overridden"))
    ).all()
    assert ev[-1].detail["exclusion_reason"] == "wrong_outcome"


async def test_invalid_reason_is_422_and_abstract_exclude_needs_none(
    client, db, project_id, criteria_id
):
    a = await _ft_article(db, project_id, criteria_id)
    url = f"/projects/{project_id}/screening/{a.id}/override"
    assert (
        await client.post(url, json={"decision": "exclude", "exclusion_reason": "bogus"})
    ).status_code == 422
    # Include clears any reason
    ok = await client.post(url, json={"decision": "include"})
    assert ok.status_code == 200 and ok.json()["exclusion_reason"] is None


async def test_not_retrievable_patch_and_undo(client, db, project_id, criteria_id):
    a = await _ft_article(db, project_id, criteria_id, status="unavailable")
    url = f"/projects/{project_id}/fulltext/{a.id}"
    r = await client.patch(url, json={"status": "not_retrievable"})
    assert r.status_code == 200 and r.json()["fulltext_status"] == "not_retrievable"
    status = await client.get(f"/projects/{project_id}/fulltext/status")
    assert status.json()["not_retrievable"] == 1
    r = await client.patch(url, json={"status": "pending"})
    assert r.json()["fulltext_status"] is None  # never left as "pending"
    kinds = {e.kind for e in (await db.scalars(select(ActivityEvent))).all()}
    assert "fulltext.status_changed" in kinds


async def test_not_retrievable_other_project_404(client, project_id):
    r = await client.patch(
        f"/projects/{project_id}/fulltext/nope", json={"status": "not_retrievable"}
    )
    assert r.status_code == 404


async def test_prisma_counts_reasons_and_not_retrieved(client, db, project_id, criteria_id):
    await _ft_article(db, project_id, criteria_id, exclusion_reason="wrong_outcome")
    await _ft_article(
        db,
        project_id,
        criteria_id,
        exclusion_reason="wrong_outcome",
        human_override=True,
        human_decision="exclude",
    )
    await _ft_article(db, project_id, criteria_id, exclusion_reason="duplicate_report")
    await _ft_article(db, project_id, criteria_id, decision="include")
    await _ft_article(db, project_id, criteria_id, status="not_retrievable")  # not assessed
    await _ft_article(db, project_id, criteria_id)  # model exclude, no human reason
    data = (await client.get(f"/projects/{project_id}/prisma-counts")).json()
    assert data["reports_sought"] == 6
    assert data["reports_not_retrieved"] == 1
    assert data["fulltext_assessed"] == 5  # the not-retrievable one is not assessed
    assert data["fulltext_excluded"] == 4
    assert data["fulltext_excluded_by_reason"] == {
        "wrong_outcome": 2,
        "duplicate_report": 1,
        "unspecified": 1,
    }


async def test_prisma_s_docx_lists_reasons(client, db, project_id, criteria_id):
    await _ft_article(db, project_id, criteria_id, exclusion_reason="wrong_outcome")
    resp = await client.get(f"/projects/{project_id}/export/prisma-s")
    assert resp.status_code == 200
    doc = Document(io.BytesIO(resp.content))
    text = "\n".join(c.text for t in doc.tables for row in t.rows for c in row.cells)
    assert "Reports not retrieved" in text
    assert "Reason: Wrong outcome" in text


async def test_abstract_exclude_needs_no_reason_even_with_a_fulltext_result(
    client, db, project_id, criteria_id
):
    a = await _ft_article(db, project_id, criteria_id, decision="include")
    url = f"/projects/{project_id}/screening/{a.id}/override"
    rows = {
        r.stage: r
        for r in (
            await db.scalars(select(ScreeningResult).where(ScreeningResult.article_id == a.id))
        )
    }

    # By stage, by result id, and the old no-field request all hit the abstract row.
    for body in (
        {"decision": "exclude", "stage": "abstract"},
        {"decision": "exclude", "result_id": rows["abstract"].id},
        {"decision": "exclude"},
    ):
        resp = await client.post(url, json=body)
        assert resp.status_code == 200, body
        assert resp.json()["stage"] == "abstract"
    await db.refresh(rows["fulltext"])
    assert rows["fulltext"].human_override is False  # the full-text row is untouched

    # The same article's full-text row still demands a reason, by id or by stage.
    for body in (
        {"decision": "exclude", "result_id": rows["fulltext"].id},
        {"decision": "exclude", "stage": "fulltext"},
    ):
        assert (await client.post(url, json=body)).status_code == 422
    ok = await client.post(
        url, json={"decision": "exclude", "stage": "fulltext", "exclusion_reason": "other"}
    )
    assert ok.status_code == 200 and ok.json()["stage"] == "fulltext"


async def test_override_unknown_result_id_is_404(client, db, project_id, criteria_id):
    a = await _ft_article(db, project_id, criteria_id)
    resp = await client.post(
        f"/projects/{project_id}/screening/{a.id}/override",
        json={"decision": "include", "result_id": "nope"},
    )
    assert resp.status_code == 404

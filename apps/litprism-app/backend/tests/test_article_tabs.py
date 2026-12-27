"""Article tabs: counts, view filters, search/source/year filters, duplicates list."""

from datetime import UTC, date, datetime

from db.models import Article, DeduplicationLog, ScreeningResult


async def _seed(db, project_id, criteria_id):
    a1 = Article(
        id="a1",
        project_id=project_id,
        title="Probiotics in Crohn",
        abstract="Text here",
        authors=[],
        source="pubmed",
        pub_date=date(2020, 5, 1),
    )
    a2 = Article(
        id="a2",
        project_id=project_id,
        title="No abstract paper",
        abstract=None,
        authors=[],
        source="upload",
        pub_date=date(2019, 1, 1),
    )
    a3 = Article(
        id="a3",
        project_id=project_id,
        title="Blank abstract",
        abstract="  ",
        authors=[],
        source="europepmc",
    )
    db.add_all([a1, a2, a3])
    db.add(
        ScreeningResult(
            id="s1",
            article_id="a1",
            project_id=project_id,
            criteria_id=criteria_id,
            stage="abstract",
            decision="exclude",
            confidence=0.9,
            reasoning="r",
            criteria_hits=[],
            model_used="m",
            llm_provider="p",
            human_override=True,
            human_decision="include",
            screened_at=datetime.now(UTC),
        )
    )
    db.add(
        DeduplicationLog(
            id="d1",
            project_id=project_id,
            kept_article_id="a1",
            duplicate_title="Probiotics in Crohn (dup)",
            match_type="doi",
        )
    )
    await db.commit()


async def test_counts_and_views(client, db, project_id, criteria_id):
    await _seed(db, project_id, criteria_id)
    counts = (await client.get(f"/projects/{project_id}/articles/counts")).json()
    assert counts == {"kept": 3, "duplicates": 1, "no_abstract": 2, "not_screened": 2}

    r = await client.get(f"/projects/{project_id}/articles?view=no_abstract")
    assert {a["id"] for a in r.json()["items"]} == {"a2", "a3"}
    r = await client.get(f"/projects/{project_id}/articles?view=not_screened")
    assert {a["id"] for a in r.json()["items"]} == {"a2", "a3"}


async def test_filters_and_decision(client, db, project_id, criteria_id):
    await _seed(db, project_id, criteria_id)
    r = await client.get(f"/projects/{project_id}/articles?q=crohn&source=pubmed&year=2020")
    items = r.json()["items"]
    assert [a["id"] for a in items] == ["a1"]
    assert items[0]["decision"] == "include"  # the human call wins
    r = await client.get(f"/projects/{project_id}/articles?year=2019")
    assert [a["id"] for a in r.json()["items"]] == ["a2"]
    assert r.json()["items"][0]["decision"] is None


async def test_duplicates_list(client, db, project_id, criteria_id):
    await _seed(db, project_id, criteria_id)
    r = await client.get(f"/projects/{project_id}/duplicates")
    body = r.json()
    assert body["total"] == 1
    assert body["items"][0]["kept_title"] == "Probiotics in Crohn"
    assert body["items"][0]["match_type"] == "doi"

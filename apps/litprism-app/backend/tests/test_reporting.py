"""Session 18.6: automation/human split, methods text, report readiness."""

from db.models import Article

from tests.test_spotcheck import _result, _run


async def _setup(db, project_id, criteria_id):
    run = await _run(db, project_id, criteria_id, rate=0.1, minimum=1)
    return run


async def test_split_counts_across_overrides(client, db, project_id, criteria_id):
    run = await _setup(db, project_id, criteria_id)
    await _result(db, project_id, criteria_id, run, "exclude", spotcheck=True)
    await _result(db, project_id, criteria_id, run, "exclude")
    # model exclude later overridden to include: counts for neither bucket
    await _result(
        db, project_id, criteria_id, run, "exclude", human_override=True, human_decision="include"
    )
    # model include overridden to exclude: a human exclusion
    await _result(
        db, project_id, criteria_id, run, "include", human_override=True, human_decision="exclude"
    )
    await _result(db, project_id, criteria_id, run, "include")
    r = await client.get(f"/projects/{project_id}/prisma-counts")
    body = r.json()
    assert body["excluded_by_automation"] == 2
    assert body["automation_excluded_spotchecked"] == 1
    assert body["excluded_by_human"] == 1
    assert body["excluded_screening"] == 3


async def test_methods_text_with_gaps_uses_placeholders(client, project_id):
    r = await client.get(f"/projects/{project_id}/methods-text")
    assert r.status_code == 200
    body = r.json()
    assert "[DATABASES AND DATES]" in body["placeholders"]
    assert "[MODEL NAME]" in body["placeholders"]
    assert "[DATABASES AND DATES]" in body["text"]


async def test_methods_text_with_data(client, db, project_id, criteria_id):
    run = await _setup(db, project_id, criteria_id)
    await _result(db, project_id, criteria_id, run, "exclude", prompt_version="p3")
    r = await client.get(f"/projects/{project_id}/methods-text")
    body = r.json()
    assert "model" in body["text"].lower()
    assert "[MODEL NAME]" not in body["placeholders"]
    assert "p3" in body["text"]
    assert "[PROMPT VERSION]" not in body["placeholders"]
    assert "1 were excluded by automation" in body["text"]


async def test_readiness_flips_as_data_changes(client, db, project_id, criteria_id):
    url = f"/projects/{project_id}/report-readiness"
    items = {i["key"]: i for i in (await client.get(url)).json()}
    assert set(items) == {
        "uncertain_decided",
        "spotcheck_complete",
        "fulltext_retrieved",
        "fulltext_decided",
        "fulltext_reasons",
        "no_stale_results",
        "upload_details",
    }
    assert items["uncertain_decided"]["ok"] is False  # nothing screened yet
    assert items["uncertain_decided"]["fix_url"]

    run = await _setup(db, project_id, criteria_id)
    await _result(db, project_id, criteria_id, run, "include")
    items = {i["key"]: i for i in (await client.get(url)).json()}
    assert items["uncertain_decided"]["ok"] is True
    assert items["uncertain_decided"]["fix_url"] is None
    assert items["spotcheck_complete"]["ok"] is True  # nothing sampled yet
    await _result(db, project_id, criteria_id, run, "exclude", spotcheck=True)
    items = {i["key"]: i for i in (await client.get(url)).json()}
    assert items["spotcheck_complete"]["ok"] is False

    art = await _result(db, project_id, criteria_id, run, "uncertain")
    items = {i["key"]: i for i in (await client.get(url)).json()}
    assert items["uncertain_decided"]["ok"] is False

    a = await db.get(Article, art.id)
    a.fulltext_status = "pending"
    await db.commit()
    items = {i["key"]: i for i in (await client.get(url)).json()}
    assert items["fulltext_retrieved"]["ok"] is False

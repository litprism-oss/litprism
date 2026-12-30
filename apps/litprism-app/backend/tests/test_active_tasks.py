"""GET /tasks/active: each kind shows while running, vanishes when done, stays private."""

import uuid
from datetime import UTC, datetime

from db.models import (
    Article,
    BenchmarkDataset,
    BenchmarkRun,
    Project,
    ScreeningRun,
    SearchRun,
    User,
)


async def _owner(db, project_id) -> User:
    project = await db.get(Project, project_id)
    return await db.get(User, project.owner_id)


async def _run(db, project_id, criteria_id, **kw) -> ScreeningRun:
    now = datetime.now(UTC)
    fields = {
        "id": str(uuid.uuid4()),
        "project_id": project_id,
        "criteria_id": criteria_id,
        "stage": "abstract",
        "status": "running",
        "total_articles": 150,
        "screened_count": 82,
        "error_count": 0,
        "created_at": now,
        "started_at": now,
    }
    fields.update(kw)
    run = ScreeningRun(**fields)
    db.add(run)
    await db.commit()
    return run


async def _tasks(client) -> list[dict]:
    resp = await client.get("/tasks/active")
    assert resp.status_code == 200
    return resp.json()["tasks"]


async def test_empty_when_nothing_runs(client, project_id):
    assert await _tasks(client) == []


async def test_live_screening_shows_progress_then_disappears(client, db, project_id, criteria_id):
    run = await _run(db, project_id, criteria_id)
    [task] = await _tasks(client)
    assert task["kind"] == "screening"
    assert task["title"] == "Abstract screening"
    assert (task["done"], task["total"]) == (82, 150)
    assert task["project_name"] == "Test Project"
    assert task["link"] == f"/projects/{project_id}/screening"
    assert task["run_id"] == run.id and task["detail"] is None

    run.status = "completed"
    await db.commit()
    assert await _tasks(client) == []


async def test_fulltext_stage_and_retry_detail(client, db, project_id, criteria_id):
    await _run(db, project_id, criteria_id, stage="fulltext", error_count=12, auto_retry_done=True)
    [task] = await _tasks(client)
    assert task["title"] == "Full-text screening"
    assert task["detail"] == "Retrying 12 records that failed"
    assert task["errors"] == 12


async def test_paused_runs_are_not_listed(client, db, project_id, criteria_id):
    await _run(db, project_id, criteria_id, status="paused")
    assert await _tasks(client) == []


async def test_batch_screening_detail(client, db, project_id, criteria_id):
    await _run(
        db,
        project_id,
        criteria_id,
        mode="batch",
        batch_jobs=[{"name": "j", "state": "running"}],
        batch_submitted_at=datetime(2026, 12, 30, 9, 0, tzinfo=UTC),
        batch_checked_at=datetime(2026, 12, 30, 10, 30, tzinfo=UTC),
    )
    [task] = await _tasks(client)
    assert task["kind"] == "batch_screening" and task["title"] == "Batch screening"
    assert task["done"] is None and task["total"] is None
    assert task["detail"] == "Waiting for Google · last checked 10:30 UTC"


async def test_benchmark_runs_for_the_owner(client, other_client, db, project_id):
    owner = await _owner(db, project_id)
    ds = BenchmarkDataset(
        slug="w", name="Wilson", description="d", criteria={}, record_count=0, relevant_count=0
    )
    db.add(ds)
    await db.commit()
    run = BenchmarkRun(
        dataset_id=ds.id, owner_id=owner.id, status="running", strategy="two-pass", total=40
    )
    db.add(run)
    await db.commit()
    [task] = await _tasks(client)
    assert task["kind"] == "benchmark"
    assert task["title"] == "Benchmark: Wilson · two-pass"
    assert (task["done"], task["total"]) == (0, 40)
    assert task["project_id"] is None and task["link"] == "/benchmarks"
    assert await _tasks(other_client) == []

    run.status = "completed"
    await db.commit()
    assert await _tasks(client) == []


async def test_fulltext_fetch_is_one_task_per_project(client, db, project_id):
    for i in range(3):
        db.add(
            Article(
                id=str(uuid.uuid4()),
                project_id=project_id,
                title=f"t{i}",
                source="pubmed",
                fulltext_status="pending",
            )
        )
    db.add(
        Article(
            id=str(uuid.uuid4()),
            project_id=project_id,
            title="done",
            source="pubmed",
            fulltext_status="retrieved",
        )
    )
    await db.commit()
    [task] = await _tasks(client)
    assert task["kind"] == "fulltext" and task["title"] == "Fetching full texts"
    assert task["detail"] == "3 records waiting"
    assert task["done"] is None and task["total"] is None


async def test_search_running_names_sources(client, db, project_id):
    run = SearchRun(
        id=str(uuid.uuid4()),
        project_id=project_id,
        review_type="systematic",
        sources=["pubmed", "europepmc"],
        status="locked",
        created_at=datetime.now(UTC),
    )
    db.add(run)
    await db.commit()
    [task] = await _tasks(client)
    assert task["kind"] == "search" and task["title"] == "Searching PubMed, Europe PMC"

    run.status = "completed"
    await db.commit()
    assert await _tasks(client) == []


async def test_other_users_never_see_my_tasks(client, other_client, db, project_id, criteria_id):
    await _run(db, project_id, criteria_id)
    assert len(await _tasks(client)) == 1
    assert await _tasks(other_client) == []

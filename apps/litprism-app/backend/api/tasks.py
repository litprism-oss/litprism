"""`GET /tasks/active`: what is running right now across the person's reviews (read only)."""

from datetime import datetime

from config import settings
from db.models import Article, BenchmarkDataset, BenchmarkRun, Project, ScreeningRun, SearchRun
from dependencies import DB, CurrentUser
from fastapi import APIRouter
from services import quota, rate_limit
from sqlalchemy import func, or_, select

from api.schemas import ActiveTaskOut, ActiveTasksOut

router = APIRouter(tags=["tasks"])

_SOURCE_NAMES = {
    "pubmed": "PubMed",
    "europepmc": "Europe PMC",
    "semanticscholar": "Semantic Scholar",
    "crossref": "Crossref",
}


def _clock(value: datetime | None) -> str | None:
    return value.strftime("%H:%M UTC") if value else None


def _batch_detail(run: ScreeningRun) -> str:
    if run.batch_submitted_at is None and not run.batch_jobs:
        return "Preparing the batch"
    checked = _clock(run.batch_checked_at)
    return f"Waiting for Google · last checked {checked}" if checked else "Waiting for Google"


def _sort_key(task: ActiveTaskOut) -> float:
    return task.started_at.timestamp() if task.started_at else 0.0


@router.get("/tasks/active", response_model=ActiveTasksOut)
async def active_tasks(user: CurrentUser, db: DB) -> ActiveTasksOut:
    projects = {
        p.id: p.name
        for p in (await db.execute(select(Project).where(Project.owner_id == user.id)))
        .scalars()
        .all()
    }
    tasks: list[ActiveTaskOut] = []
    if projects:
        ids = list(projects)

        runs = (
            (
                await db.execute(
                    select(ScreeningRun).where(
                        ScreeningRun.project_id.in_(ids),
                        or_(
                            ScreeningRun.status.in_(("running", "pending")),
                            (ScreeningRun.status == "paused")
                            & (ScreeningRun.paused_reason == quota.DAILY_LIMIT),
                        ),
                    )
                )
            )
            .scalars()
            .all()
        )
        for r in runs:
            batch = r.mode == "batch"
            full = r.stage == "fulltext"
            detail = None
            if batch:
                detail = _batch_detail(r)
            elif r.status == "paused" and r.resume_at:
                detail = quota.paused_message(r.resume_at)
            elif r.auto_retry_pending:
                detail = f"Retrying {r.error_count} records that failed"
            tasks.append(
                ActiveTaskOut(
                    kind="batch_screening" if batch else "screening",
                    project_id=r.project_id,
                    project_name=projects[r.project_id],
                    title=(
                        "Batch screening"
                        if batch
                        else "Full-text screening"
                        if full
                        else "Abstract screening"
                    ),
                    done=None if batch else r.screened_count,
                    total=None if batch else r.total_articles,
                    errors=r.error_count or 0,
                    started_at=r.started_at or r.created_at,
                    detail=detail,
                    link=f"/projects/{r.project_id}/screening",
                    run_id=r.id,
                    status="paused" if r.status == "paused" else "running",
                    resume_at=r.resume_at if r.status == "paused" else None,
                    rpm_limit=None if batch else rate_limit.rpm_for_model(settings.llm_model),
                )
            )

        searches = (
            (
                await db.execute(
                    select(SearchRun).where(
                        SearchRun.project_id.in_(ids), SearchRun.status == "locked"
                    )
                )
            )
            .scalars()
            .all()
        )
        for s in searches:
            names = ", ".join(_SOURCE_NAMES.get(x, str(x).title()) for x in (s.sources or []))
            tasks.append(
                ActiveTaskOut(
                    kind="search",
                    project_id=s.project_id,
                    project_name=projects[s.project_id],
                    title=f"Searching {names}" if names else "Searching",
                    done=None,
                    total=None,
                    errors=0,
                    started_at=s.locked_at or s.created_at,
                    detail=None,
                    link=f"/projects/{s.project_id}/search",
                    run_id=s.id,
                )
            )

        waiting = (
            await db.execute(
                select(Article.project_id, func.count())
                .where(Article.project_id.in_(ids), Article.fulltext_status == "pending")
                .group_by(Article.project_id)
            )
        ).all()
        for project_id, count in waiting:
            tasks.append(
                ActiveTaskOut(
                    kind="fulltext",
                    project_id=project_id,
                    project_name=projects[project_id],
                    title="Fetching full texts",
                    done=None,
                    total=None,
                    errors=0,
                    started_at=None,
                    detail=f"{count} records waiting",
                    link=f"/projects/{project_id}/fulltext",
                    run_id=None,
                )
            )

    benchmarks = (
        await db.execute(
            select(BenchmarkRun, BenchmarkDataset.name)
            .join(BenchmarkDataset, BenchmarkDataset.id == BenchmarkRun.dataset_id)
            .where(
                BenchmarkRun.owner_id == user.id,
                BenchmarkRun.status.not_in(("completed", "failed")),
            )
        )
    ).all()
    for b, dataset_name in benchmarks:
        model_name = b.model or settings.llm_model
        tracked = b.mode != "batch" and (b.total or 0) > 0
        tasks.append(
            ActiveTaskOut(
                kind="benchmark",
                project_id=None,
                project_name=None,
                title=f"Benchmark: {dataset_name} · {b.strategy}",
                done=b.processed if tracked else None,
                total=b.total if tracked else None,
                errors=0,
                started_at=b.created_at,
                detail=(
                    quota.paused_message(b.resume_at)
                    if b.status == "paused" and b.resume_at
                    else f"Waiting for Google · last checked {_clock(b.batch_checked_at)}"
                    if b.mode == "batch" and b.batch_checked_at
                    else "Waiting for Google"
                    if b.mode == "batch"
                    else None
                ),
                link="/benchmarks",
                run_id=b.id,
                status="paused" if b.status == "paused" else "running",
                resume_at=b.resume_at if b.status == "paused" else None,
                rpm_limit=None if b.mode == "batch" else rate_limit.rpm_for_model(model_name),
            )
        )

    tasks.sort(key=_sort_key, reverse=True)
    return ActiveTasksOut(tasks=tasks)

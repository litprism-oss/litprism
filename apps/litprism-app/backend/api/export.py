from datetime import date
from typing import Annotated, Literal

from db.engine import get_db
from db.models import (
    Article,
    Criteria,
    DeduplicationLog,
    Project,
    ScreeningResult,
    SearchRun,
    SourceQuery,
    UploadRecord,
)
from dependencies import CurrentUser, get_owned_project
from fastapi import APIRouter, Depends, HTTPException, Query
from services import activity, reporting
from services.exclusion import NOT_RETRIEVABLE, awaiting_fulltext_count, fulltext_reason_counts
from services.export import (
    build_audit_log_csv,
    export_articles,
    generate_prisma_s_docx,
    load_ai_use,
)
from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import Response

from api.schemas import MethodsTextOut, PRISMAFlowCountsOut, ReadinessItemOut

DB = Annotated[AsyncSession, Depends(get_db)]

router = APIRouter(prefix="/projects", tags=["export"], dependencies=[Depends(get_owned_project)])

_CONTENT_TYPES = {
    "ris": "application/x-research-info-systems",
    "nbib": "text/plain",
    "csv": "text/csv",
    "json": "application/json",
    "asreview": "application/zip",
}

_DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


async def _source_queries_and_uploads(
    project_id: str, db: AsyncSession
) -> tuple[list[SourceQuery], list[UploadRecord]]:
    runs_result = await db.execute(
        select(SearchRun).where(SearchRun.project_id == project_id).order_by(SearchRun.created_at)
    )
    run_ids = [r.id for r in runs_result.scalars()]
    source_queries: list[SourceQuery] = []
    if run_ids:
        sq_result = await db.execute(
            select(SourceQuery)
            .where(SourceQuery.search_run_id.in_(run_ids))
            .order_by(SourceQuery.searched_at)
        )
        source_queries = list(sq_result.scalars())

    ur_result = await db.execute(
        select(UploadRecord)
        .where(UploadRecord.project_id == project_id)
        .order_by(UploadRecord.uploaded_at)
    )
    return source_queries, list(ur_result.scalars())


async def _prisma_counts(
    project_id: str,
    source_queries: list[SourceQuery],
    upload_records: list[UploadRecord],
    db: AsyncSession,
) -> PRISMAFlowCountsOut:
    """
    PRISMA 2020 flow counts under the active criteria version. Human overrides win over
    the model's decision; error tombstones are not counted as screened.
    """
    dedup_result = await db.execute(
        select(func.count()).where(DeduplicationLog.project_id == project_id)
    )
    duplicates_removed: int = dedup_result.scalar_one() or 0

    active_criteria_result = await db.execute(
        select(Criteria)
        .where(Criteria.project_id == project_id, Criteria.superseded_at.is_(None))
        .order_by(Criteria.version.desc())
        .limit(1)
    )
    active_criteria = active_criteria_result.scalar_one_or_none()

    # (stage, decision) -> distinct article count
    by_decision: dict[tuple[str, str], int] = {}
    if active_criteria:
        effective = case(
            (
                ScreeningResult.human_override & ScreeningResult.human_decision.isnot(None),
                ScreeningResult.human_decision,
            ),
            else_=ScreeningResult.decision,
        )
        rows = await db.execute(
            select(
                ScreeningResult.stage,
                effective.label("decision"),
                func.count(ScreeningResult.article_id.distinct()),
            )
            .join(Article, Article.id == ScreeningResult.article_id)
            .where(
                ScreeningResult.project_id == project_id,
                ScreeningResult.criteria_id == active_criteria.id,
                ScreeningResult.decision != "error",
                # Reports marked not retrievable were not assessed at full text.
                or_(
                    ScreeningResult.stage != "fulltext",
                    Article.fulltext_status.is_(None),
                    Article.fulltext_status != NOT_RETRIEVABLE,
                ),
            )
            .group_by(ScreeningResult.stage, effective)
        )
        by_decision = {(stage, decision): n for stage, decision, n in rows.all()}

    def stage_total(stage: str) -> int:
        return sum(n for (s, _), n in by_decision.items() if s == stage)

    has_fulltext = stage_total("fulltext") > 0
    by_automation = by_human = spotchecked = 0
    if active_criteria:
        rows = await db.execute(
            select(
                ScreeningResult.human_override,
                ScreeningResult.human_decision,
                ScreeningResult.decision,
                ScreeningResult.spotcheck,
            ).where(
                ScreeningResult.project_id == project_id,
                ScreeningResult.criteria_id == active_criteria.id,
                ScreeningResult.stage == "abstract",
                ScreeningResult.decision != "error",
            )
        )
        for override, human_decision, decision, spot in rows.all():
            if override and human_decision is not None:
                by_human += human_decision == "exclude"
            elif decision == "exclude":
                by_automation += 1
                spotchecked += bool(spot)
    sought, not_retrieved, by_reason = await fulltext_reason_counts(
        project_id, active_criteria.id if active_criteria else None, db
    )
    awaiting = await awaiting_fulltext_count(
        project_id, active_criteria.id if active_criteria else None, db
    )

    return PRISMAFlowCountsOut(
        db_records=sum(sq.result_count or 0 for sq in source_queries),
        other_records=sum(ur.record_count or 0 for ur in upload_records),
        duplicates_removed=duplicates_removed,
        records_screened=stage_total("abstract"),
        excluded_screening=by_decision.get(("abstract", "exclude"), 0),
        uncertain=by_decision.get(("abstract", "uncertain"), 0),
        fulltext_assessed=stage_total("fulltext") if has_fulltext else None,
        fulltext_excluded=by_decision.get(("fulltext", "exclude"), 0) if has_fulltext else None,
        studies_included=by_decision.get(("fulltext", "include"), 0),
        abstract_passed_no_fulltext=awaiting,
        reports_sought=sought,
        reports_not_retrieved=not_retrieved,
        fulltext_excluded_by_reason=by_reason,
        excluded_by_automation=by_automation,
        excluded_by_human=by_human,
        automation_excluded_spotchecked=spotchecked,
    )


@router.get("/{project_id}/prisma-counts", response_model=PRISMAFlowCountsOut)
async def get_prisma_counts(project_id: str, db: DB) -> PRISMAFlowCountsOut:
    if await db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    source_queries, upload_records = await _source_queries_and_uploads(project_id, db)
    return await _prisma_counts(project_id, source_queries, upload_records, db)


@router.get("/{project_id}/methods-text", response_model=MethodsTextOut)
async def get_methods_text(project_id: str, db: DB) -> MethodsTextOut:
    """A methods paragraph on how AI was used, built from the project's real data (no LLM)."""
    from api.screening import spotcheck_summary

    source_queries, upload_records = await _source_queries_and_uploads(project_id, db)
    counts = await _prisma_counts(project_id, source_queries, upload_records, db)
    spot = await spotcheck_summary(project_id, db)
    text, placeholders = await reporting.build_methods_text(
        project_id, counts.model_dump(), spot.model_dump(), db
    )
    return MethodsTextOut(text=text, placeholders=placeholders)


@router.get("/{project_id}/report-readiness", response_model=list[ReadinessItemOut])
async def get_report_readiness(project_id: str, db: DB) -> list[ReadinessItemOut]:
    """Pre-publish checklist: what is still open before the review can be reported."""
    from api.screening import spotcheck_summary

    source_queries, upload_records = await _source_queries_and_uploads(project_id, db)
    counts = await _prisma_counts(project_id, source_queries, upload_records, db)
    spot = await spotcheck_summary(project_id, db)
    ft_rows = await db.execute(
        select(Article.fulltext_status, func.count())
        .where(Article.project_id == project_id, Article.fulltext_status.isnot(None))
        .group_by(Article.fulltext_status)
    )
    by_status = dict(ft_rows.all())
    fulltext = {k: by_status.get(k, 0) for k in ("pending", "unavailable", "error")}
    active = (
        await db.scalars(
            select(Criteria)
            .where(Criteria.project_id == project_id, Criteria.superseded_at.is_(None))
            .order_by(Criteria.version.desc())
            .limit(1)
        )
    ).first()
    stale = 0
    if active:
        stale = (
            await db.scalar(
                select(func.count()).where(
                    ScreeningResult.project_id == project_id,
                    ScreeningResult.criteria_id != active.id,
                )
            )
            or 0
        )
    items = await reporting.build_readiness(
        project_id, counts.model_dump(), spot.model_dump(), fulltext, stale, db
    )
    return [ReadinessItemOut(**i) for i in items]


async def _record_download(db: AsyncSession, project_id: str, user_id: str, what: str) -> None:
    await activity.record(
        db,
        project_id,
        activity.EXPORT_DOWNLOADED,
        f"Downloaded {what}.",
        user_id=user_id,
        detail={"export": what},
    )
    await db.commit()


@router.get("/{project_id}/export/audit-log")
async def export_audit_log(project_id: str, db: DB, user: CurrentUser) -> Response:
    """CSV of every screening result with the model, prompt, criteria and human decision."""
    if await db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")
    body = await build_audit_log_csv(project_id, db)
    await _record_download(db, project_id, user.id, "the screening audit log")
    return Response(
        content=body,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="audit-log_{date.today()}.csv"'},
    )


@router.get("/{project_id}/export/prisma-s")
async def export_prisma_s(project_id: str, db: DB, user: CurrentUser) -> Response:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    source_queries, upload_records = await _source_queries_and_uploads(project_id, db)
    counts = await _prisma_counts(project_id, source_queries, upload_records, db)
    prisma_counts = counts.model_dump()

    ai_use = await load_ai_use(project_id, db)
    docx_bytes = generate_prisma_s_docx(
        project, source_queries, upload_records, prisma_counts, ai_use
    )
    safe_name = project.name.replace(" ", "_")
    filename = f"PRISMA-S_{safe_name}_{date.today()}.docx"
    await _record_download(db, project_id, user.id, "the PRISMA-S search report")

    return Response(
        content=docx_bytes,
        media_type=_DOCX_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{project_id}/export/{fmt}")
async def export(
    project_id: str,
    fmt: Literal["ris", "nbib", "csv", "json", "asreview"],
    db: DB,
    user: CurrentUser,
    decision: str | None = Query(None),
) -> Response:
    if await db.get(Project, project_id) is None:
        raise HTTPException(status_code=404, detail="Project not found")

    file_bytes, filename = await export_articles(project_id, db, decision, fmt)
    await _record_download(
        db,
        project_id,
        user.id,
        f"articles as {fmt.upper()}" + (f" ({decision} only)" if decision else ""),
    )

    return Response(
        content=file_bytes,
        media_type=_CONTENT_TYPES[fmt],
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

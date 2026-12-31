import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from config import settings
from db.engine import get_db
from db.models import Article, Project, ScreeningResult, ScreeningRun
from db.models import Criteria as DBCriteria
from dependencies import CurrentUser, OwnedProject, get_owned_project, require_member
from enums import ExclusionReason
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from litprism.screen.criteria import Criteria
from litprism.screen.models import ReviewType as ScreenReviewType
from litprism.screen.screener import Screener
from services import activity, quota, rate_limit, sample, spotcheck
from services.exclusion import suggest_reason
from services.label_check import (
    LabelRow,
    NothingScreenedError,
    compare_project,
    norm_doi,
    parse_labels,
)
from services.screening import fulltext_candidates_stmt, get_fulltext_eligible_articles
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from tasks.batch import cancel_batch_run, submit_batch_run
from tasks.screening import screen_coordinator

from api.schemas import (
    ArticleWithResult,
    ArticleWithResultListOut,
    CriteriaHitOut,
    FulltextScreeningEligibilityOut,
    HumanOverrideRequest,
    LabelCheckOut,
    PreviewCriteriaHit,
    RetryFailedOut,
    ScreeningPreviewRequest,
    ScreeningPreviewResult,
    ScreeningResultOut,
    ScreeningRunCreate,
    ScreeningRunOut,
    ScreeningRunUpdate,
    SpotcheckSummaryOut,
    SpotcheckVerdictRequest,
)

router = APIRouter(
    prefix="/projects", tags=["screening"], dependencies=[Depends(get_owned_project)]
)

DB = Annotated[AsyncSession, Depends(get_db)]


@router.post("/{project_id}/screening/preview", response_model=list[ScreeningPreviewResult])
async def screening_preview(
    project_id: str,
    body: ScreeningPreviewRequest,
    db: DB,
) -> list[ScreeningPreviewResult]:
    # 1. Load project (404 if not found)
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    # 2. Build screen-package Criteria
    criteria = Criteria(
        review_type=to_screen_review_type(project.review_type),
        inclusion=body.criteria.inclusion,
        exclusion=body.criteria.exclusion,
    )

    # 3. Build screener
    screener = Screener.from_env()

    # 4. body.articles satisfies ScreenableArticle (Protocol: id, title, abstract)
    results, errors = await screener.ascreen_batch(body.articles, criteria, stage="abstract")

    # 5. Map ScreeningResult → ScreeningPreviewResult
    output: list[ScreeningPreviewResult] = []

    for result in results:
        hits = [
            PreviewCriteriaHit(
                criterion=hit.criterion,
                criterion_type=hit.criterion_type,
                assessment=hit.assessment,
                supporting_quote=hit.supporting_quote,
                unassessable_reason=hit.unassessable_reason,
            )
            for hit in result.criteria_hits
        ]
        output.append(
            ScreeningPreviewResult(
                article_id=result.article_id,
                decision=result.decision,
                confidence=result.confidence,
                reasoning=result.reasoning,
                criteria_hits=hits,
                model_used=result.model_used,
            )
        )

    # 6. Map errors → uncertain tombstone results (no DB write)
    for error in errors:
        output.append(
            ScreeningPreviewResult(
                article_id=error.article_id,
                decision="uncertain",
                confidence=0.0,
                reasoning=str(error.cause),
                criteria_hits=[],
                model_used="error",
            )
        )

    return output


# ---------------------------------------------------------------------------
# Screening run routes
# ---------------------------------------------------------------------------


def to_screen_review_type(review_type: str) -> ScreenReviewType:
    """The one place a project's review type becomes the screen package's `ReviewType`."""
    return ScreenReviewType(review_type)


def _spotcheck_settings(review_type: str, body: ScreeningRunCreate) -> tuple[float, int]:
    """The run's spot-check rate and minimum: the request's, else the review type's default.
    A rate of 0 means off (also the default for rapid, literature and state-of-the-art)."""
    if body.spotcheck_rate is not None:
        return body.spotcheck_rate, body.spotcheck_min or 0
    return spotcheck.default_settings(review_type) or (0.0, 0)


def _stage_label(stage: str) -> str:
    return "full-text" if stage == "fulltext" else "title and abstract"


BATCH_NEEDS_GEMINI = "Batch needs a Gemini model."
ACTIVE_RUN_MESSAGE = "Screening is still running. Wait for it to finish, or pause it."


async def _reject_if_run_active(db: AsyncSession, project_id: str, stage: str) -> None:
    """One active run per project and stage: a second one would screen the same articles twice."""
    active = await db.scalar(
        select(ScreeningRun.id)
        .where(ScreeningRun.project_id == project_id)
        .where(ScreeningRun.stage == stage)
        .where(ScreeningRun.status.in_(["pending", "running"]))
        .limit(1)
    )
    if active is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=ACTIVE_RUN_MESSAGE)


def _with_daily_calls(run: ScreeningRun) -> ScreeningRunOut:
    """The run as the API returns it, plus today's AI call count (and what is left)."""
    out = ScreeningRunOut.model_validate(run)
    out.daily_calls_used, out.daily_calls_left = quota.daily_calls()
    out.estimated_calls = max(run.total_articles - run.screened_count, 0)
    out.expected_minutes = rate_limit.expected_minutes(out.estimated_calls, settings.llm_model)
    out.rpm_limit = rate_limit.rpm_for_model(settings.llm_model)
    return out


@router.post(
    "/{project_id}/screening/run",
    status_code=202,
    response_model=ScreeningRunOut,
    dependencies=[Depends(require_member)],
)
async def create_or_resume_screening_run(
    project_id: str,
    body: ScreeningRunCreate,
    db: DB,
    user: CurrentUser,
) -> ScreeningRunOut:
    """
    Creates a new screening run or resumes an existing incomplete one.
    If an incomplete run exists for the active criteria + stage, re-dispatches
    screen_coordinator. Otherwise creates a new ScreeningRun row.
    """
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    # Load active criteria (superseded_at IS NULL, highest version).
    active_criteria = (
        await db.scalars(
            select(DBCriteria)
            .where(DBCriteria.project_id == project_id)
            .where(DBCriteria.superseded_at.is_(None))
            .order_by(DBCriteria.version.desc())
            .limit(1)
        )
    ).first()
    if active_criteria is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active criteria found — create criteria before screening",
        )

    if body.mode == "batch":
        if settings.llm_provider != "gemini":
            raise HTTPException(status_code=422, detail=BATCH_NEEDS_GEMINI)
        if body.stage != "abstract":
            raise HTTPException(
                status_code=422, detail="Batch is for title and abstract screening only."
            )

    await _reject_if_run_active(db, project_id, body.stage)

    # Find an existing incomplete run for this criteria version + stage.
    existing_run = (
        await db.scalars(
            select(ScreeningRun)
            .where(ScreeningRun.project_id == project_id)
            .where(ScreeningRun.criteria_id == active_criteria.id)
            .where(ScreeningRun.stage == body.stage)
            .where(ScreeningRun.status.in_(["pending", "running", "paused"]))
            .limit(1)
        )
    ).first()

    if existing_run is not None:
        # The coordinator ignores paused runs, so un-pause before re-dispatching.
        if existing_run.status == "paused":
            existing_run.status = "pending"
            existing_run.paused_reason = None
            existing_run.resume_at = None
        existing_run.resumed_at = datetime.now(UTC)
        await activity.record(
            db,
            project_id,
            activity.SCREENING_RESUMED,
            f"Resumed {_stage_label(existing_run.stage)} screening "
            f"(criteria version {active_criteria.version}).",
            user_id=user.id,
            detail={"run_id": existing_run.id, "stage": existing_run.stage},
        )
        await db.commit()
        screen_coordinator.delay(existing_run.id)
        return _with_daily_calls(existing_run)

    # Count articles in this project for the total_articles field.
    total_articles = (
        await db.scalar(select(func.count(Article.id)).where(Article.project_id == project_id))
    ) or 0

    rate, minimum = _spotcheck_settings(project.review_type, body)
    new_run = ScreeningRun(
        id=str(uuid.uuid4()),
        project_id=project_id,
        criteria_id=active_criteria.id,
        stage=body.stage,
        status="pending",
        total_articles=total_articles,
        screened_count=0,
        error_count=0,
        chunk_size=body.chunk_size,
        spotcheck_rate=rate,
        spotcheck_min=minimum,
        mode=body.mode,
        created_at=datetime.now(UTC),
    )
    db.add(new_run)
    await activity.record(
        db,
        project_id,
        activity.SCREENING_STARTED,
        f"Started {_stage_label(body.stage)} screening of {total_articles} articles "
        f"(criteria version {active_criteria.version}).",
        user_id=user.id,
        detail={
            "run_id": new_run.id,
            "stage": body.stage,
            "criteria_version": active_criteria.version,
            "total_articles": total_articles,
        },
    )
    await db.commit()
    if body.mode == "batch":
        submit_batch_run.delay(new_run.id)
    else:
        screen_coordinator.delay(new_run.id)
    return _with_daily_calls(new_run)


@router.get("/{project_id}/screening/runs", response_model=list[ScreeningRunOut])
async def list_screening_runs(
    project_id: str,
    db: DB,
) -> list[ScreeningRunOut]:
    runs = (
        await db.scalars(
            select(ScreeningRun)
            .where(ScreeningRun.project_id == project_id)
            .order_by(ScreeningRun.created_at.desc())
        )
    ).all()

    # Compute include counts per run. Legacy rows (screening_run_id IS NULL) are
    # attributed to the run whose criteria_id matches — fallback for pre-migration data.
    out = []
    for run in runs:
        obj = ScreeningRunOut.model_validate(run)
        n = await db.scalar(
            select(func.count())
            .where(ScreeningResult.project_id == project_id)
            .where(ScreeningResult.decision == "include")
            .where(
                (ScreeningResult.screening_run_id == run.id)
                | (
                    ScreeningResult.screening_run_id.is_(None)
                    & (ScreeningResult.criteria_id == run.criteria_id)
                )
            )
        )
        obj.included_count = n or 0
        out.append(obj)
    return out


@router.get("/{project_id}/screening/runs/{run_id}", response_model=ScreeningRunOut)
async def get_screening_run(
    project_id: str,
    run_id: str,
    db: DB,
) -> ScreeningRunOut:
    run = await db.get(ScreeningRun, run_id)
    if run is None or run.project_id != project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Screening run not found")
    return run


@router.post(
    "/{project_id}/screening/runs/{run_id}/resume",
    status_code=202,
    response_model=ScreeningRunOut,
    dependencies=[Depends(require_member)],
)
async def resume_screening_run(
    project_id: str,
    run_id: str,
    db: DB,
    user: CurrentUser,
) -> ScreeningRunOut:
    run = await db.get(ScreeningRun, run_id)
    if run is None or run.project_id != project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Screening run not found")
    if run.status == "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot resume a completed run",
        )
    if run.status == "running":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Run is already running",
        )
    run.status = "pending"
    run.paused_reason = None
    run.resume_at = None
    run.resumed_at = datetime.now(UTC)
    await activity.record(
        db,
        project_id,
        activity.SCREENING_RESUMED,
        f"Resumed {_stage_label(run.stage)} screening.",
        user_id=user.id,
        detail={"run_id": run.id, "stage": run.stage},
    )
    await db.commit()
    screen_coordinator.delay(run.id)
    return run


@router.patch("/{project_id}/screening/runs/{run_id}", response_model=ScreeningRunOut)
async def update_screening_run(
    project_id: str,
    run_id: str,
    body: ScreeningRunUpdate,
    db: DB,
) -> ScreeningRunOut:
    run = await db.get(ScreeningRun, run_id)
    if run is None or run.project_id != project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Screening run not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(run, field, value)
    await db.commit()
    return run


@router.delete("/{project_id}/screening/runs/{run_id}", status_code=204)
async def delete_screening_run(
    project_id: str,
    run_id: str,
    db: DB,
    user: CurrentUser,
) -> None:
    run = await db.get(ScreeningRun, run_id)
    if run is None or run.project_id != project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Screening run not found")
    if run.status in ("running", "pending"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete a run that is currently active — pause it first",
        )
    results = (
        await db.scalars(select(ScreeningResult).where(ScreeningResult.screening_run_id == run_id))
    ).all()
    # Human overrides are the audit trail — never delete them silently.
    overridden = sum(1 for r in results if r.human_override)
    if overridden:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot delete a run with {overridden} human-overridden decision(s)",
        )
    # Delete associated results then the run itself
    for r in results:
        await db.delete(r)
    await activity.record(
        db,
        project_id,
        activity.SCREENING_CANCELLED,
        f"Discarded a {_stage_label(run.stage)} screening run with {len(results)} results.",
        user_id=user.id,
        detail={"run_id": run_id, "stage": run.stage},
    )
    await db.delete(run)
    await db.commit()


@router.post("/{project_id}/screening/runs/{run_id}/cancel", response_model=ScreeningRunOut)
async def cancel_screening_run(
    project_id: str,
    run_id: str,
    db: DB,
    user: CurrentUser,
) -> ScreeningRunOut:
    run = await db.get(ScreeningRun, run_id)
    if run is None or run.project_id != project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Screening run not found")
    if run.status == "paused" and run.paused_reason == quota.DAILY_LIMIT:
        run.status = "cancelled"
        run.completed_at = datetime.now(UTC)
        run.paused_reason = None
        run.resume_at = None
        await activity.record(
            db,
            project_id,
            activity.SCREENING_CANCELLED,
            f"Cancelled {_stage_label(run.stage)} screening at {run.screened_count} "
            f"of {run.total_articles} articles.",
            user_id=user.id,
            detail={"run_id": run.id, "stage": run.stage},
        )
        await db.commit()
        return run
    if run.status in ("completed", "paused", "cancelled", "failed"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot pause a run with status '{run.status}'",
        )
    if run.mode == "batch":
        # A batch run cannot be paused: cancel its jobs at Google. Records whose answers were
        # not stored yet stay unscreened, and a new run (live or batch) can take them.
        run.status = "cancelled"
        run.completed_at = datetime.now(UTC)
        await activity.record(
            db,
            project_id,
            activity.SCREENING_PAUSED,
            f"Cancelled batch {_stage_label(run.stage)} screening at {run.screened_count} "
            f"of {run.total_articles} articles.",
            user_id=user.id,
            detail={"run_id": run.id, "stage": run.stage, "mode": "batch"},
        )
        await db.commit()
        cancel_batch_run.delay(run.id)
        return run
    run.status = "paused"
    await activity.record(
        db,
        project_id,
        activity.SCREENING_PAUSED,
        f"Paused {_stage_label(run.stage)} screening at {run.screened_count} "
        f"of {run.total_articles} articles.",
        user_id=user.id,
        detail={"run_id": run.id, "stage": run.stage},
    )
    await db.commit()
    return run


# ---------------------------------------------------------------------------
# Screening results + override (Session 10.4)
# ---------------------------------------------------------------------------


def _effective_decision(sr: ScreeningResult) -> str:
    return sr.human_decision if sr.human_override and sr.human_decision else sr.decision


def _result_to_out(
    sr: ScreeningResult, criteria_versions: dict[str, int] | None = None
) -> ScreeningResultOut:
    hits = [CriteriaHitOut(**h) for h in (sr.criteria_hits or [])]
    return ScreeningResultOut(
        id=sr.id,
        article_id=sr.article_id,
        decision=_effective_decision(sr),
        confidence=sr.confidence,
        reasoning=sr.reasoning,
        criteria_hits=hits,
        stage=sr.stage,
        model_used=sr.model_used,
        screened_at=sr.screened_at,
        human_override=sr.human_override,
        human_decision=sr.human_decision,
        human_note=sr.human_note,
        prompt_version=sr.prompt_version,
        temperature=sr.temperature,
        seed=sr.seed,
        criteria_version=(criteria_versions or {}).get(sr.criteria_id),
        exclusion_reason=sr.exclusion_reason,
        suggested_reason=suggest_reason(sr.criteria_hits) if sr.stage == "fulltext" else None,
        spotcheck=sr.spotcheck,
        spotcheck_verdict=sr.spotcheck_verdict,
    )


async def _criteria_versions(project_id: str, db: AsyncSession) -> dict[str, int]:
    rows = await db.execute(
        select(DBCriteria.id, DBCriteria.version).where(DBCriteria.project_id == project_id)
    )
    return {cid: v for cid, v in rows.all()}


@router.get("/{project_id}/screening/results", response_model=ArticleWithResultListOut)
async def list_screening_results(
    project_id: str,
    db: DB,
    run_id: str | None = Query(default=None),
    criteria_id: str | None = Query(default=None),
    stage: Literal["abstract", "fulltext"] | None = Query(default=None),
    decision: str | None = Query(default=None),
    spotcheck: Literal["pending", "done"] | None = Query(default=None),
    fulltext_candidate: bool = Query(default=False),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
) -> ArticleWithResultListOut:
    """Return project articles with their screening result for a specific run (or latest)."""
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    # Subquery: latest screening_result id per article, optionally scoped to a run.
    # Legacy rows (screening_run_id IS NULL) are attributed to the run whose criteria_id
    # matches — fallback for results written before the migration added this column.
    sr_filter = ScreeningResult.project_id == project_id
    # The review's current numbers for a stage under one criteria version, whichever run
    # wrote each result.
    if criteria_id:
        sr_filter = sr_filter & (ScreeningResult.criteria_id == criteria_id)
    if stage:
        sr_filter = sr_filter & (ScreeningResult.stage == stage)
    if run_id:
        target_run = await db.get(ScreeningRun, run_id)
        if target_run is None or target_run.project_id != project_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Screening run not found"
            )
        sr_filter = sr_filter & (
            (ScreeningResult.screening_run_id == run_id)
            | (
                ScreeningResult.screening_run_id.is_(None)
                & (ScreeningResult.criteria_id == target_run.criteria_id)
            )
        )

    latest_sr_subq = (
        select(
            ScreeningResult.article_id,
            func.max(ScreeningResult.screened_at).label("max_screened_at"),
        )
        .where(sr_filter)
        .group_by(ScreeningResult.article_id)
        .subquery()
    )

    # Join articles → latest screening result
    base_q = (
        select(Article, ScreeningResult)
        .outerjoin(
            latest_sr_subq,
            Article.id == latest_sr_subq.c.article_id,
        )
        .outerjoin(
            ScreeningResult,
            (ScreeningResult.article_id == latest_sr_subq.c.article_id)
            & (ScreeningResult.screened_at == latest_sr_subq.c.max_screened_at),
        )
        .where(Article.project_id == project_id)
    )

    if decision:
        has_override = ScreeningResult.human_override.is_(
            True
        ) & ScreeningResult.human_decision.isnot(None)
        effective = case(
            (has_override, ScreeningResult.human_decision),
            else_=ScreeningResult.decision,
        )
        base_q = base_q.where(effective == decision)

    if fulltext_candidate:
        # Articles that go to full text: abstract include or uncertain under the active criteria.
        active = await _get_active_criteria(project_id, db)
        candidates = fulltext_candidates_stmt(project_id, active.id if active else None)
        base_q = base_q.where(Article.id.in_(candidates.with_only_columns(Article.id)))

    if spotcheck == "pending":
        base_q = base_q.where(
            ScreeningResult.spotcheck.is_(True), ScreeningResult.spotcheck_verdict.is_(None)
        )
    elif spotcheck == "done":
        base_q = base_q.where(ScreeningResult.spotcheck_verdict.isnot(None))

    total = await db.scalar(select(func.count()).select_from(base_q.subquery()))

    rows = (
        await db.execute(
            base_q.order_by(Article.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()

    versions = await _criteria_versions(project_id, db)
    items: list[ArticleWithResult] = []
    for article, sr in rows:
        result_out = _result_to_out(sr, versions) if sr is not None else None
        aw = ArticleWithResult.model_validate(article)
        aw.screening_result = result_out
        items.append(aw)

    return ArticleWithResultListOut(items=items, total=total or 0, page=page, page_size=page_size)


@router.post(
    "/{project_id}/screening/runs/{run_id}/retry-failed",
    status_code=202,
    response_model=RetryFailedOut,
    dependencies=[Depends(require_member)],
)
async def retry_failed_screening(
    project_id: str,
    run_id: str,
    db: DB,
    user: CurrentUser,
) -> RetryFailedOut:
    """
    Re-screen the articles of a finished run that could not be screened.

    Deletes the run's error tombstones, takes them off its counters and puts the SAME run back
    to running: no new run row. Anything else still unscreened under the criteria is picked up
    by the coordinator too, but with one active run per stage that is just the failed articles.
    """
    run = await db.get(ScreeningRun, run_id)
    if run is None or run.project_id != project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Screening run not found")
    await _reject_if_run_active(db, project_id, run.stage)

    error_results = (
        await db.scalars(
            select(ScreeningResult)
            .where(ScreeningResult.project_id == project_id)
            .where(ScreeningResult.criteria_id == run.criteria_id)
            .where(ScreeningResult.stage == run.stage)
            .where(ScreeningResult.decision == "error")
        )
    ).all()

    if not error_results:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No failed articles found for this run",
        )

    count = len(error_results)
    mine = sum(1 for er in error_results if er.screening_run_id == run.id)
    for er in error_results:
        await db.delete(er)
    await db.flush()

    run.error_count = max((run.error_count or 0) - mine, 0)
    run.screened_count = max((run.screened_count or 0) - mine, 0)
    run.status = "running"
    run.completed_at = None
    run.resumed_at = datetime.now(UTC)
    await activity.record(
        db,
        project_id,
        activity.SCREENING_RESUMED,
        f"Retried {count} articles that could not be screened.",
        user_id=user.id,
        detail={"run_id": run.id, "stage": run.stage, "retried": count},
    )
    await db.commit()

    screen_coordinator.delay(run.id)

    return RetryFailedOut(deleted=count, requeued=count, run_id=run.id)


async def _apply_override(
    db: AsyncSession,
    project_id: str,
    sr: ScreeningResult,
    decision: str,
    note: str | None,
    exclusion_reason: ExclusionReason | None,
    user_id: str,
    extra_detail: dict | None = None,
) -> None:
    """Record a human decision on a result and log it. The caller commits."""
    article_id = sr.article_id
    before = _effective_decision(sr)
    article = await db.get(Article, article_id)
    title = (article.title if article else None) or "Untitled article"
    if len(title) > 80:
        title = title[:77].rstrip() + "..."
    sr.human_override = True
    sr.human_decision = decision
    sr.human_note = note
    sr.exclusion_reason = (
        exclusion_reason.value
        if sr.stage == "fulltext" and decision == "exclude" and exclusion_reason
        else None
    )
    sr.overridden_at = datetime.now(UTC)
    sr.overridden_by = user_id
    await activity.record(
        db,
        project_id,
        activity.DECISION_OVERRIDDEN,
        f"Changed \u201c{title}\u201d from {before.capitalize()} to {decision.capitalize()}.",
        user_id=user_id,
        detail={
            "article_id": article_id,
            "from": before,
            "to": decision,
            "note": note,
            "stage": sr.stage,
            "exclusion_reason": sr.exclusion_reason,
            **(extra_detail or {}),
        },
    )


@router.post("/{project_id}/screening/{article_id}/override", response_model=ScreeningResultOut)
async def override_screening_decision(
    project_id: str,
    article_id: str,
    body: HumanOverrideRequest,
    db: DB,
    user: CurrentUser,
) -> ScreeningResultOut:
    """Apply a human override to one screening result of an article (see HumanOverrideRequest)."""
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    stmt = (
        select(ScreeningResult)
        .where(ScreeningResult.project_id == project_id)
        .where(ScreeningResult.article_id == article_id)
    )
    if body.result_id is not None:
        stmt = stmt.where(ScreeningResult.id == body.result_id)
    elif body.stage is not None:
        stmt = stmt.where(ScreeningResult.stage == body.stage)
    else:
        # Old clients: the abstract result when there is one, else the newest result.
        stmt = stmt.order_by((ScreeningResult.stage == "abstract").desc())
    sr = (await db.scalars(stmt.order_by(ScreeningResult.screened_at.desc()).limit(1))).first()

    if sr is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No screening result found for this article",
        )

    if sr.stage == "fulltext" and body.decision == "exclude" and body.exclusion_reason is None:
        raise HTTPException(
            status_code=422,
            detail="A reason is required to exclude an article at full-text stage",
        )

    await _apply_override(
        db, project_id, sr, body.decision, body.note, body.exclusion_reason, user.id
    )
    await db.commit()
    await db.refresh(sr)
    return _result_to_out(sr, await _criteria_versions(project_id, db))


# ---------------------------------------------------------------------------
# Full-text screening (Session 15)
# ---------------------------------------------------------------------------


async def _get_active_criteria(project_id: str, db: AsyncSession) -> DBCriteria | None:
    return (
        await db.scalars(
            select(DBCriteria)
            .where(DBCriteria.project_id == project_id)
            .where(DBCriteria.superseded_at.is_(None))
            .order_by(DBCriteria.version.desc())
            .limit(1)
        )
    ).first()


async def _fulltext_eligibility_counts(
    project_id: str, db: AsyncSession
) -> FulltextScreeningEligibilityOut:
    """
    Count full-text candidates (effective abstract decision include or uncertain under the
    active criteria), broken down by retrieval status, plus how many already have a
    full-text result.
    """
    criteria = await _get_active_criteria(project_id, db)
    candidates = fulltext_candidates_stmt(project_id, criteria.id if criteria else None).subquery()
    rows = (
        await db.execute(
            select(candidates.c.fulltext_status, func.count()).group_by(
                candidates.c.fulltext_status
            )
        )
    ).all()
    counts: dict[str | None, int] = {status: n for status, n in rows}
    retrieved = counts.get("retrieved", 0)
    assessed = 0
    if criteria is not None:
        assessed = (
            await db.scalar(
                select(func.count(ScreeningResult.article_id.distinct())).where(
                    ScreeningResult.project_id == project_id,
                    ScreeningResult.criteria_id == criteria.id,
                    ScreeningResult.stage == "fulltext",
                    ScreeningResult.decision != "error",
                    ScreeningResult.article_id.in_(select(candidates.c.id)),
                )
            )
            or 0
        )
    return FulltextScreeningEligibilityOut(
        eligible=retrieved,
        candidates_total=sum(counts.values()),
        retrieved=retrieved,
        unavailable=counts.get("unavailable", 0),
        assessed=assessed,
    )


@router.get(
    "/{project_id}/screening/fulltext-eligibility",
    response_model=FulltextScreeningEligibilityOut,
)
async def get_fulltext_eligibility(
    project_id: str,
    db: DB,
) -> FulltextScreeningEligibilityOut:
    """Returns counts to inform the full-text screening UI."""
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return await _fulltext_eligibility_counts(project_id, db)


@router.post(
    "/{project_id}/screening/fulltext-run",
    status_code=202,
    response_model=ScreeningRunOut,
    dependencies=[Depends(require_member)],
)
async def start_fulltext_screening(
    project_id: str,
    body: ScreeningRunCreate,
    db: DB,
    user: CurrentUser,
) -> ScreeningRunOut:
    """
    Start a full-text screening run for full-text candidates (abstract include or uncertain)
    that have retrieved full text available.
    """
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    criteria = await _get_active_criteria(project_id, db)
    if criteria is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active criteria — set up criteria first",
        )

    await _reject_if_run_active(db, project_id, "fulltext")

    eligibility = await _fulltext_eligibility_counts(project_id, db)
    if eligibility.eligible == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No articles ready for full-text screening. Run full-text retrieval first.",
        )

    # Same cursor the coordinator uses, so total_articles matches what will actually be screened.
    to_screen = await get_fulltext_eligible_articles(project_id, db, criteria_id=criteria.id)
    if not to_screen:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="All eligible articles have already been full-text screened",
        )

    run = ScreeningRun(
        id=str(uuid.uuid4()),
        project_id=project_id,
        criteria_id=criteria.id,
        stage="fulltext",
        status="pending",
        total_articles=len(to_screen),
        screened_count=0,
        error_count=0,
        chunk_size=body.chunk_size,
        created_at=datetime.now(UTC),
    )
    db.add(run)
    await activity.record(
        db,
        project_id,
        activity.SCREENING_STARTED,
        f"Started full-text screening of {len(to_screen)} articles "
        f"(criteria version {criteria.version}).",
        user_id=user.id,
        detail={
            "run_id": run.id,
            "stage": "fulltext",
            "criteria_version": criteria.version,
            "total_articles": len(to_screen),
        },
    )
    await db.commit()

    screen_coordinator.delay(run.id)
    return run


@router.post("/{project_id}/screening/label-check", response_model=LabelCheckOut)
async def label_check(
    project_id: str, db: DB, file: Annotated[UploadFile, File()]
) -> LabelCheckOut:
    """Compare the AI's decisions with the reviewer's own labels from a CSV.

    Uses the latest AI decision per article (human overrides are ignored on purpose, they
    are the reviewer's labels). No LLM calls: it only reads existing screening results.
    """
    raw = await file.read(5_000_001)
    if len(raw) > 5_000_000:
        raise HTTPException(status_code=413, detail="File is larger than 5 MB.")
    try:
        rows = parse_labels(raw)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return _label_check_out(await _label_check_result(db, project_id, rows))


async def _label_check_result(db: AsyncSession, project_id: str, rows):
    try:
        return await compare_project(db, project_id, rows)
    except NothingScreenedError:
        raise HTTPException(status_code=409, detail="Screen some articles first.") from None


def _label_check_out(result) -> LabelCheckOut:
    m = result.metrics
    return LabelCheckOut(
        uploaded=result.uploaded,
        matched=result.matched,
        unmatched=result.unmatched,
        relevant=m.relevant if m else 0,
        recall=m.recall if m else None,
        precision=m.precision if m else None,
        specificity=m.specificity if m else None,
        work_saved=m.work_saved if m else 0.0,
        missed=result.missed_total,
        missed_titles=result.missed_titles,
    )


@router.post("/{project_id}/screening/label-check/sample", response_model=LabelCheckOut)
async def label_check_sample(project: OwnedProject, db: DB) -> LabelCheckOut:
    """Label check for a sample review, using the authors' decisions bundled with the dataset."""
    dataset = sample.load(project.sample_slug) if project.sample_slug else None
    if dataset is None:
        raise HTTPException(status_code=404, detail="This review is not a sample review.")
    rows = [
        LabelRow(r["title"], norm_doi(r.get("doi")), bool(r["label"])) for r in dataset["records"]
    ]
    return _label_check_out(await _label_check_result(db, project.id, rows))


# ---------------------------------------------------------------------------
# Human spot-check of model exclusions (Session 18.5)
# ---------------------------------------------------------------------------


@router.get("/{project_id}/screening/spotcheck-summary", response_model=SpotcheckSummaryOut)
async def spotcheck_summary(project_id: str, db: DB) -> SpotcheckSummaryOut:
    """Progress and the estimated miss rate for the latest run that has a spot-check."""
    run = (
        await db.scalars(
            select(ScreeningRun)
            .where(ScreeningRun.project_id == project_id, ScreeningRun.stage == "abstract")
            .where(ScreeningRun.spotcheck_rate > 0)
            .order_by(ScreeningRun.created_at.desc())
            .limit(1)
        )
    ).first()
    if run is None:
        return SpotcheckSummaryOut(enabled=False)

    rows = (
        await db.execute(
            select(ScreeningResult.spotcheck_verdict, func.count())
            .where(
                ScreeningResult.screening_run_id == run.id,
                ScreeningResult.spotcheck.is_(True),
            )
            .group_by(ScreeningResult.spotcheck_verdict)
        )
    ).all()
    by_verdict = {v: n for v, n in rows}
    confirmed = by_verdict.get("confirmed", 0)
    overturned = by_verdict.get("overturned", 0)
    checked = confirmed + overturned
    excluded_total = (
        await db.scalar(
            select(func.count()).where(
                ScreeningResult.screening_run_id == run.id, ScreeningResult.decision == "exclude"
            )
        )
    ) or 0
    interval = spotcheck.wilson_interval(overturned, checked)
    return SpotcheckSummaryOut(
        enabled=True,
        run_id=run.id,
        rate=run.spotcheck_rate,
        minimum=run.spotcheck_min,
        excluded_total=excluded_total,
        sample_size=sum(by_verdict.values()),
        checked=checked,
        confirmed=confirmed,
        overturned=overturned,
        estimated_miss_rate=overturned / checked if checked else None,
        ci_low=interval[0] if interval else None,
        ci_high=interval[1] if interval else None,
        advice=spotcheck.advice(checked, overturned),
    )


@router.post("/{project_id}/screening/{article_id}/spotcheck", response_model=ScreeningResultOut)
async def spotcheck_verdict(
    project_id: str,
    article_id: str,
    body: SpotcheckVerdictRequest,
    db: DB,
    user: CurrentUser,
) -> ScreeningResultOut:
    """Confirm a sampled model exclusion, or overturn it (which applies a normal override)."""
    sr = (
        await db.scalars(
            select(ScreeningResult)
            .where(ScreeningResult.project_id == project_id)
            .where(ScreeningResult.article_id == article_id)
            .where(ScreeningResult.spotcheck.is_(True))
            .order_by(ScreeningResult.screened_at.desc())
            .limit(1)
        )
    ).first()
    if sr is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="This article is not in the spot-check sample",
        )
    if sr.spotcheck_verdict is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="This article was already spot-checked"
        )

    if body.verdict == "overturned":
        await _apply_override(
            db,
            project_id,
            sr,
            body.decision,
            body.note,
            None,
            user.id,
            extra_detail={"spotcheck": True},
        )
        sr.spotcheck_verdict = "overturned"
    else:
        article = await db.get(Article, article_id)
        title = (article.title if article else None) or "Untitled article"
        if len(title) > 80:
            title = title[:77].rstrip() + "..."
        sr.spotcheck_verdict = "confirmed"
        if body.note:
            sr.human_note = body.note
        await activity.record(
            db,
            project_id,
            activity.SPOTCHECK_CONFIRMED,
            f"Spot-check: confirmed the exclusion of \u201c{title}\u201d.",
            user_id=user.id,
            detail={"article_id": article_id, "note": body.note},
        )
    await db.commit()
    await db.refresh(sr)
    return _result_to_out(sr, await _criteria_versions(project_id, db))

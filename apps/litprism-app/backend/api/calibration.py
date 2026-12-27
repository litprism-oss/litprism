from datetime import UTC, datetime
from typing import Annotated

from db.engine import get_db
from db.models import Article, CalibrationItem, CalibrationRound, Project
from db.models import Criteria as DBCriteria
from dependencies import CurrentUser, get_owned_project, require_member
from fastapi import APIRouter, Depends, HTTPException, status
from litprism.screen.criteria import Criteria
from litprism.screen.screener import Screener
from services import activity
from services.calibration import (
    cohens_kappa,
    disagreement_criteria,
    is_include,
    kappa_band,
)
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from api.schemas import (
    CalibrationDecision,
    CalibrationItemOut,
    CalibrationRoundDetail,
    CalibrationRoundOut,
    CalibrationStart,
    CalibrationSummary,
    DisagreementCriterion,
    PreviewCriteriaHit,
)
from api.screening import to_screen_review_type

router = APIRouter(
    prefix="/projects", tags=["calibration"], dependencies=[Depends(get_owned_project)]
)

DB = Annotated[AsyncSession, Depends(get_db)]

MODEL_ERROR = "error"  # model_decision of an item the model could not assess


def _item_out(item: CalibrationItem) -> CalibrationItemOut:
    out = CalibrationItemOut(
        id=item.id,
        article_id=item.article_id,
        title=item.article.title,
        abstract=item.article.abstract,
        journal=item.article.journal,
        user_decision=item.user_decision,
        decided_at=item.decided_at,
    )
    if item.user_decision is not None:  # reveal the model only after the user has decided
        out.model_decision = item.model_decision
        out.model_confidence = item.model_confidence
        out.model_reasoning = item.model_reasoning
        out.criteria_hits = [PreviewCriteriaHit(**h) for h in item.criteria_hits]
        if item.model_decision != MODEL_ERROR:
            out.agrees = is_include(item.user_decision) == is_include(item.model_decision)
    return out


def _pairs(items: list[CalibrationItem]) -> list[tuple[bool, bool]]:
    return [
        (is_include(i.user_decision), is_include(i.model_decision))
        for i in items
        if i.user_decision is not None and i.model_decision != MODEL_ERROR
    ]


def _round_out(rnd: CalibrationRound, version: int) -> CalibrationRoundOut:
    decided = [i for i in rnd.items if i.user_decision is not None]
    kappa = cohens_kappa(_pairs(rnd.items)) if rnd.status == "complete" else None
    return CalibrationRoundOut(
        id=rnd.id,
        project_id=rnd.project_id,
        criteria_id=rnd.criteria_id,
        criteria_version=version,
        created_at=rnd.created_at,
        sample_size=rnd.sample_size,
        status=rnd.status,
        decided=len(decided),
        kappa=kappa,
    )


async def _load_round(db: AsyncSession, project_id: str, round_id: str) -> CalibrationRound:
    rnd = (
        await db.execute(
            select(CalibrationRound)
            .where(CalibrationRound.id == round_id, CalibrationRound.project_id == project_id)
            .options(selectinload(CalibrationRound.items).selectinload(CalibrationItem.article))
        )
    ).scalar_one_or_none()
    if rnd is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Calibration not found")
    return rnd


def _summary(rnd: CalibrationRound, criteria: DBCriteria) -> CalibrationSummary:
    pairs = _pairs(rnd.items)
    agree = sum(1 for u, m in pairs if u == m)
    kappa = cohens_kappa(pairs)
    disagreeing = [
        i.criteria_hits
        for i in rnd.items
        if i.user_decision is not None
        and i.model_decision != MODEL_ERROR
        and is_include(i.user_decision) != is_include(i.model_decision)
    ]
    crit = disagreement_criteria(disagreeing, list(criteria.inclusion), list(criteria.exclusion))
    return CalibrationSummary(
        total=len(pairs),
        agreement=agree,
        disagreements=len(pairs) - agree,
        errors=sum(1 for i in rnd.items if i.model_decision == MODEL_ERROR),
        kappa=None if kappa is None else round(kappa, 3),
        kappa_band=kappa_band(kappa),
        disagreement_criteria=[
            DisagreementCriterion(criterion_id=c, text=t, count=n) for c, t, n in crit
        ],
    )


async def _detail(db: AsyncSession, rnd: CalibrationRound) -> CalibrationRoundDetail:
    criteria = await db.get(DBCriteria, rnd.criteria_id)
    base = _round_out(rnd, criteria.version)
    return CalibrationRoundDetail(
        **base.model_dump(),
        items=[_item_out(i) for i in rnd.items],
        summary=_summary(rnd, criteria) if rnd.status == "complete" else None,
    )


@router.post(
    "/{project_id}/calibration",
    status_code=201,
    response_model=CalibrationRoundDetail,
    dependencies=[Depends(require_member)],
)
async def start_calibration(
    project_id: str, body: CalibrationStart, db: DB, user: CurrentUser
) -> CalibrationRoundDetail:
    """Draw a random sample (not used in an earlier round), screen it with the active criteria
    and store the model's calls. They are hidden until the user decides each article."""
    project = await db.get(Project, project_id)
    criteria = (
        await db.execute(
            select(DBCriteria).where(
                DBCriteria.project_id == project_id, DBCriteria.superseded_at.is_(None)
            )
        )
    ).scalar_one_or_none()
    if criteria is None:
        raise HTTPException(status_code=422, detail="Save your criteria before calibrating")

    used = (
        select(CalibrationItem.article_id)
        .join(CalibrationRound)
        .where(CalibrationRound.project_id == project_id)
    )
    articles = (
        (
            await db.execute(
                select(Article)
                .where(
                    Article.project_id == project_id,
                    Article.abstract.is_not(None),
                    Article.abstract != "",
                    Article.id.not_in(used),
                )
                .order_by(func.random())
                .limit(body.sample_size)
            )
        )
        .scalars()
        .all()
    )
    if not articles:
        raise HTTPException(
            status_code=422,
            detail="No articles with abstracts left to calibrate on",
        )

    screen_criteria = Criteria(
        review_type=to_screen_review_type(project.review_type),
        inclusion=list(criteria.inclusion),
        exclusion=list(criteria.exclusion),
    )
    screener = Screener.from_env()
    results, errors = await screener.ascreen_batch(articles, screen_criteria, stage="abstract")
    by_id = {r.article_id: r for r in results}
    failed = {e.article_id: str(e.cause) for e in errors}

    rnd = CalibrationRound(
        project_id=project_id,
        criteria_id=criteria.id,
        created_by=user.id,
        created_at=datetime.now(UTC),
        sample_size=len(articles),
        status="open",
    )
    db.add(rnd)
    await db.flush()
    for pos, art in enumerate(articles):
        r = by_id.get(art.id)
        db.add(
            CalibrationItem(
                round_id=rnd.id,
                article_id=art.id,
                position=pos,
                # A failed model call is not a decision: store "error", never "uncertain".
                model_decision=r.decision if r else MODEL_ERROR,
                model_confidence=r.confidence if r else 0.0,
                model_reasoning=r.reasoning if r else failed.get(art.id, "Model unavailable"),
                criteria_hits=[
                    {
                        "criterion": h.criterion,
                        "criterion_type": h.criterion_type,
                        "assessment": str(h.assessment),
                        "supporting_quote": h.supporting_quote,
                        "unassessable_reason": h.unassessable_reason,
                    }
                    for h in (r.criteria_hits if r else [])
                ],
            )
        )
    await activity.record(
        db,
        project_id,
        activity.CALIBRATION_STARTED,
        f"Started calibration on {len(articles)} articles (criteria v{criteria.version}).",
        user_id=user.id,
        detail={"round_id": rnd.id, "sample_size": len(articles)},
    )
    await db.commit()
    return await _detail(db, await _load_round(db, project_id, rnd.id))


@router.get("/{project_id}/calibration", response_model=list[CalibrationRoundOut])
async def list_calibration_rounds(project_id: str, db: DB) -> list[CalibrationRoundOut]:
    rounds = (
        (
            await db.execute(
                select(CalibrationRound)
                .where(CalibrationRound.project_id == project_id)
                .options(selectinload(CalibrationRound.items))
                .order_by(CalibrationRound.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    versions = {
        c.id: c.version
        for c in (
            await db.execute(select(DBCriteria).where(DBCriteria.project_id == project_id))
        ).scalars()
    }
    return [_round_out(r, versions.get(r.criteria_id, 0)) for r in rounds]


@router.get("/{project_id}/calibration/{round_id}", response_model=CalibrationRoundDetail)
async def get_calibration_round(project_id: str, round_id: str, db: DB) -> CalibrationRoundDetail:
    return await _detail(db, await _load_round(db, project_id, round_id))


@router.post(
    "/{project_id}/calibration/{round_id}/items/{item_id}",
    response_model=CalibrationItemOut,
    dependencies=[Depends(require_member)],
)
async def decide_calibration_item(
    project_id: str,
    round_id: str,
    item_id: str,
    body: CalibrationDecision,
    db: DB,
    user: CurrentUser,
) -> CalibrationItemOut:
    rnd = await _load_round(db, project_id, round_id)
    item = next((i for i in rnd.items if i.id == item_id), None)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")
    if item.user_decision is not None:
        # The model's call is already revealed: changing your answer now would defeat the pilot.
        raise HTTPException(status_code=409, detail="You already decided this article")
    item.user_decision = body.decision
    item.decided_at = datetime.now(UTC)
    if rnd.status == "open" and all(i.user_decision is not None for i in rnd.items):
        rnd.status = "complete"
        criteria = await db.get(DBCriteria, rnd.criteria_id)
        summary = _summary(rnd, criteria)
        kappa_txt = "n/a" if summary.kappa is None else f"{summary.kappa:.2f}"
        await activity.record(
            db,
            project_id,
            activity.CALIBRATION_COMPLETED,
            f"Finished calibration: {summary.agreement} of {summary.total} agreed, "
            f"kappa {kappa_txt} (criteria v{criteria.version}).",
            user_id=user.id,
            detail={"round_id": rnd.id, "kappa": summary.kappa, "agreement": summary.agreement},
        )
    await db.commit()
    return _item_out(item)

from datetime import UTC, datetime, timedelta
from typing import Annotated

from config import settings
from db.engine import get_db
from db.models import BenchmarkDataset, BenchmarkRecord, BenchmarkRun
from dependencies import CurrentUser, Member
from fastapi import APIRouter, Depends, HTTPException, status
from litprism.screen.strategies import ESCALATION_STRATEGIES, get_strategy
from services import criteria_check, quota, rate_limit
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from tasks.batch import submit_batch_benchmark
from tasks.benchmark import run_benchmark

from api.schemas import (
    BenchmarkCompareRow,
    BenchmarkCriteriaIn,
    BenchmarkDatasetOut,
    BenchmarkRunIn,
    BenchmarkRunOut,
    CriteriaCheckOut,
)

router = APIRouter(prefix="/benchmarks", tags=["benchmarks"])
DB = Annotated[AsyncSession, Depends(get_db)]

# A live run with no progress for this long lost its worker; show it as failed instead of "running".
_STALE_AFTER = timedelta(minutes=30)
_BATCH_STALE_AFTER = timedelta(hours=26)


async def _expire_stale(db: AsyncSession) -> None:
    cutoff = datetime.now(UTC) - _STALE_AFTER
    batch_cutoff = datetime.now(UTC) - _BATCH_STALE_AFTER  # Google answers within 24 hours
    stale = (
        await db.execute(
            select(BenchmarkRun).where(
                BenchmarkRun.status.in_(("pending", "running")),
                or_(
                    (BenchmarkRun.mode != "batch")
                    & (func.coalesce(BenchmarkRun.progress_at, BenchmarkRun.created_at) < cutoff),
                    (BenchmarkRun.mode == "batch") & (BenchmarkRun.created_at < batch_cutoff),
                ),
            )
        )
    ).scalars()
    for run in stale:
        run.status, run.error, run.completed_at = "failed", "Timed out", datetime.now(UTC)
    await db.commit()


@router.get("", response_model=list[BenchmarkDatasetOut])
async def list_benchmarks(_: CurrentUser, db: DB) -> list[BenchmarkDatasetOut]:
    await _expire_stale(db)
    datasets = (
        (await db.execute(select(BenchmarkDataset).order_by(BenchmarkDataset.name))).scalars().all()
    )
    out = []
    for ds in datasets:
        latest = (
            await db.execute(
                select(BenchmarkRun)
                .where(BenchmarkRun.dataset_id == ds.id)
                .order_by(BenchmarkRun.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        with_abstract = await db.scalar(
            select(func.count())
            .select_from(BenchmarkRecord)
            .where(BenchmarkRecord.dataset_id == ds.id, BenchmarkRecord.abstract.is_not(None))
        )
        out.append(
            BenchmarkDatasetOut(
                slug=ds.slug,
                name=ds.name,
                description=ds.description,
                source=ds.source,
                criteria=ds.criteria,
                record_count=ds.record_count,
                relevant_count=ds.relevant_count,
                records_with_abstract=with_abstract or 0,
                default_escalation_model=settings.llm_escalation_model.strip() or None,
                latest_run=BenchmarkRunOut.model_validate(latest) if latest else None,
            )
        )
    return out


@router.get("/compare", response_model=list[BenchmarkCompareRow])
async def compare_benchmarks(_: CurrentUser, db: DB) -> list[BenchmarkCompareRow]:
    """Per dataset x strategy x model, the latest completed run's metrics. No LLM calls."""
    await _expire_stale(db)
    rows = (
        await db.execute(
            select(BenchmarkRun, BenchmarkDataset)
            .join(BenchmarkDataset, BenchmarkDataset.id == BenchmarkRun.dataset_id)
            .where(BenchmarkRun.status == "completed", BenchmarkRun.metrics.is_not(None))
            .order_by(BenchmarkRun.completed_at.desc(), BenchmarkRun.created_at.desc())
        )
    ).all()
    abstracts = {
        ds_id: n
        for ds_id, n in (
            await db.execute(
                select(BenchmarkRecord.dataset_id, func.count())
                .where(BenchmarkRecord.abstract.is_not(None))
                .group_by(BenchmarkRecord.dataset_id)
            )
        ).all()
    }
    seen: set[tuple[str, str, str | None, str | None, str | None]] = set()
    out: list[BenchmarkCompareRow] = []
    for run, ds in rows:  # newest first: the first row of each key is the latest run
        model = run.model_used or run.model
        key = (ds.slug, run.strategy, model, run.escalation_model, run.criteria_label)
        if key in seen:
            continue
        seen.add(key)
        out.append(
            BenchmarkCompareRow(
                dataset_slug=ds.slug,
                dataset_name=ds.name,
                strategy=run.strategy,
                model=model,
                run_id=run.id,
                completed_at=run.completed_at,
                metrics=run.metrics,
                calls=run.calls,
                input_tokens=run.input_tokens,
                output_tokens=run.output_tokens,
                duration_seconds=run.duration_seconds,
                excluded_from_scoring=run.excluded_from_scoring,
                escalation_model=run.escalation_model,
                repeats=run.repeats or 1,
                criteria_label=run.criteria_label,
                criteria=run.criteria,
                escalated=run.escalated,
                escalated_share=(
                    round(run.escalated / abstracts[ds.id], 4)
                    if run.escalated is not None and abstracts.get(ds.id)
                    else None
                ),
            )
        )
    out.sort(
        key=lambda r: (
            r.dataset_name,
            r.strategy,
            r.model or "",
            r.escalation_model or "",
            r.criteria_label or "",
        )
    )
    return out


@router.post("/{slug}/criteria-check", response_model=CriteriaCheckOut)
async def check_benchmark_criteria(
    slug: str, user: Member, db: DB, body: BenchmarkCriteriaIn | None = None
) -> CriteriaCheckOut:
    """What the criteria check finds in a dataset's published criteria, or in the reworded
    criteria of the body (read-only, not stored)."""
    ds = (
        await db.execute(select(BenchmarkDataset).where(BenchmarkDataset.slug == slug))
    ).scalar_one_or_none()
    if ds is None:
        raise HTTPException(status_code=404, detail="Benchmark not found")
    samples = (
        (
            await db.execute(
                select(BenchmarkRecord.title, BenchmarkRecord.abstract)
                .where(BenchmarkRecord.dataset_id == ds.id, BenchmarkRecord.abstract.is_not(None))
                .order_by(func.random())
                .limit(criteria_check.SAMPLE_COUNT)
            )
        )
        .tuples()
        .all()
    )
    out = await criteria_check.run(
        review_type=None,
        inclusion=body.inclusion if body else list(ds.criteria.get("inclusion", [])),
        exclusion=body.exclusion if body else list(ds.criteria.get("exclusion", [])),
        samples=[(t, a) for t, a in samples],
    )
    return CriteriaCheckOut(issues=[i.model_dump() for i in out.issues], model_used=out.model_used)


def _variant(body: BenchmarkRunIn, ds: BenchmarkDataset) -> tuple[dict | None, str | None]:
    """The reworded criteria to store and their label; (None, None) when none were given or
    they equal the published wording."""
    if body.criteria is None:
        return None, None
    variant = {"inclusion": body.criteria.inclusion, "exclusion": body.criteria.exclusion}
    published = {
        k: [str(i).strip() for i in ds.criteria.get(k, [])] for k in ("inclusion", "exclusion")
    }
    if variant == published:
        return None, None
    return variant, (body.criteria_label or "").strip() or "Reworded criteria"


@router.post("/{slug}/run", response_model=BenchmarkRunOut, status_code=status.HTTP_202_ACCEPTED)
async def start_benchmark(
    slug: str, user: Member, db: DB, body: BenchmarkRunIn | None = None
) -> BenchmarkRunOut:
    """Screen a built-in dataset with the configured LLM, using the chosen strategy (and
    optionally another model). One run at a time, because it spends LLM calls and the free
    tier rate-limits quickly."""
    body = body or BenchmarkRunIn()
    strategy = get_strategy(body.strategy)
    if body.mode == "batch":
        if body.repeats > 1:
            raise HTTPException(
                status_code=422, detail="Repeated runs are not available as a batch."
            )
        if settings.llm_provider != "gemini":
            raise HTTPException(status_code=422, detail="Batch needs a Gemini model.")
        if body.strategy in ESCALATION_STRATEGIES:
            raise HTTPException(
                status_code=422,
                detail="Strategies that ask a stronger model about unsure records run now, "
                "not as a batch.",
            )
    model = (body.model or "").strip() or None
    escalation_model = None
    if body.strategy in ESCALATION_STRATEGIES:
        escalation_model = (
            (body.escalation_model or "").strip() or settings.llm_escalation_model.strip() or None
        )
        if escalation_model is None:
            raise HTTPException(
                status_code=422, detail="Choose a stronger model to ask about unsure records."
            )
        if escalation_model == (model or settings.llm_model):
            raise HTTPException(
                status_code=422,
                detail="The stronger model must be different from the model that screens first.",
            )
    await _expire_stale(db)
    ds = (
        await db.execute(select(BenchmarkDataset).where(BenchmarkDataset.slug == slug))
    ).scalar_one_or_none()
    if ds is None:
        raise HTTPException(status_code=404, detail="Benchmark not found")
    active = (
        await db.execute(
            select(BenchmarkRun.id)
            .where(BenchmarkRun.status.in_(("pending", "running", "paused")))
            .limit(1)
        )
    ).first()
    if active:
        raise HTTPException(
            status_code=409, detail="A benchmark is already running. Wait for it to finish."
        )
    with_abstract = await db.scalar(
        select(func.count())
        .select_from(BenchmarkRecord)
        .where(BenchmarkRecord.dataset_id == ds.id, BenchmarkRecord.abstract.is_not(None))
    )
    variant, variant_label = _variant(body, ds)
    run = BenchmarkRun(
        dataset_id=ds.id,
        owner_id=user.id,
        criteria=variant,
        criteria_label=variant_label,
        status="pending",
        total=ds.record_count,
        strategy=body.strategy,
        model=model,
        escalation_model=escalation_model,
        mode=body.mode,
        repeats=body.repeats,
    )
    run.total = ds.record_count * body.repeats
    db.add(run)
    await db.commit()
    await db.refresh(run)
    if body.mode == "batch":
        submit_batch_benchmark.delay(run.id)
    else:
        run_benchmark.delay(run.id)
    out = BenchmarkRunOut.model_validate(run)
    out.estimated_calls = (with_abstract or 0) * strategy.calls_per_record * body.repeats
    out.daily_calls_used, out.daily_calls_left = quota.daily_calls(model)
    out.expected_minutes = rate_limit.expected_minutes(out.estimated_calls, model)
    out.rpm_limit = rate_limit.rpm_for_model(model)
    if escalation_model:
        out.escalation_note = "plus one stronger-model call per unsure record (often 10–30 %)"
    return out


@router.get("/runs/{run_id}", response_model=BenchmarkRunOut)
async def get_run(run_id: str, _: CurrentUser, db: DB) -> BenchmarkRunOut:
    await _expire_stale(db)
    run = await db.get(BenchmarkRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return BenchmarkRunOut.model_validate(run)


@router.post("/runs/{run_id}/resume", response_model=BenchmarkRunOut)
async def resume_run(run_id: str, _: Member, db: DB) -> BenchmarkRunOut:
    """ "Try now": continue a run paused at the AI's daily limit without waiting."""
    run = await db.get(BenchmarkRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    if run.status != "paused":
        raise HTTPException(
            status_code=409, detail=f"Cannot resume a run with status '{run.status}'"
        )
    run.status, run.paused_reason, run.resume_at = "pending", None, None
    run.progress_at = datetime.now(UTC)  # queued again: the no-progress clock restarts
    await db.commit()
    await db.refresh(run)
    run_benchmark.delay(run.id)
    return BenchmarkRunOut.model_validate(run)


@router.post("/runs/{run_id}/cancel", response_model=BenchmarkRunOut)
async def cancel_run(run_id: str, _: Member, db: DB) -> BenchmarkRunOut:
    """Stop a paused run for good; the records already scored are dropped."""
    run = await db.get(BenchmarkRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    if run.status != "paused":
        raise HTTPException(
            status_code=409, detail=f"Cannot cancel a run with status '{run.status}'"
        )
    run.status, run.error, run.completed_at = "failed", "Cancelled", datetime.now(UTC)
    run.paused_reason, run.resume_at, run.partial = None, None, None
    await db.commit()
    await db.refresh(run)
    return BenchmarkRunOut.model_validate(run)

"""Reporting AI use (Session 18.6): methods text and the pre-publish checklist.

Deterministic string building from real project data. No LLM. Anything unknown becomes a
[BRACKETED] placeholder and is never invented.
"""

from datetime import date, datetime

from db.models import (
    CalibrationRound,
    Criteria,
    ScreeningResult,
    SearchRun,
    SourceQuery,
    UploadRecord,
)
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.calibration import cohens_kappa, is_include

LITPRISM_VERSION = "0.1.0"


def _day(value: date | datetime | str | None) -> str | None:
    if value is None:
        return None
    if hasattr(value, "strftime"):
        return value.strftime("%d %B %Y")
    return str(value)[:10]


def _n(value: int) -> str:
    return f"{value:,}"


async def _kappa(project_id: str, db: AsyncSession) -> tuple[float | None, int | None]:
    rnd = (
        await db.scalars(
            select(CalibrationRound)
            .where(CalibrationRound.project_id == project_id, CalibrationRound.status == "complete")
            .order_by(CalibrationRound.created_at.desc())
            .limit(1)
        )
    ).first()
    if rnd is None:
        return None, None
    await db.refresh(rnd, ["items"])
    pairs = [
        (is_include(i.user_decision), is_include(i.model_decision))
        for i in rnd.items
        if i.user_decision is not None and i.model_decision != "error"
    ]
    return cohens_kappa(pairs), len(pairs)


async def build_methods_text(
    project_id: str, counts: dict, spot: dict, db: AsyncSession
) -> tuple[str, list[str]]:
    """Return (text, placeholders). `counts` is PRISMAFlowCountsOut, `spot` SpotcheckSummaryOut."""
    placeholders: list[str] = []

    def ph(name: str) -> str:
        token = f"[{name}]"
        if token not in placeholders:
            placeholders.append(token)
        return token

    # Sources
    run_ids = list(
        (await db.scalars(select(SearchRun.id).where(SearchRun.project_id == project_id))).all()
    )
    sqs = []
    if run_ids:
        sqs = list(
            (
                await db.scalars(
                    select(SourceQuery)
                    .where(SourceQuery.search_run_id.in_(run_ids))
                    .order_by(SourceQuery.searched_at)
                )
            ).all()
        )
    uploads = list(
        (
            await db.scalars(
                select(UploadRecord)
                .where(UploadRecord.project_id == project_id)
                .order_by(UploadRecord.uploaded_at)
            )
        ).all()
    )
    sources: list[str] = []
    for sq in sqs:
        when = _day(sq.searched_at) or ph("DATE SEARCHED")
        sources.append(f"{sq.source} (searched {when})")
    for up in uploads:
        name = up.source_label or ph("DATABASE NAME")
        when = _day(up.date_searched) or ph("DATE SEARCHED")
        sources.append(f"{name} (uploaded file, searched {when})")

    paras: list[str] = []
    identified = counts["db_records"] + counts["other_records"]
    if sources:
        paras.append(
            f"We searched {'; '.join(sources)}, identifying {_n(identified)} records. "
            f"After removing {_n(counts['duplicates_removed'])} duplicates, "
            f"{_n(counts['records_screened'])} records were screened."
        )
    else:
        paras.append(
            f"We searched {ph('DATABASES AND DATES')}, identifying {_n(identified)} records. "
            f"After removing {_n(counts['duplicates_removed'])} duplicates, "
            f"{_n(counts['records_screened'])} records were screened."
        )

    # Criteria and model
    crit = (
        await db.scalars(
            select(Criteria)
            .where(Criteria.project_id == project_id, Criteria.superseded_at.is_(None))
            .order_by(Criteria.version.desc())
            .limit(1)
        )
    ).first()
    model_row = (
        await db.execute(
            select(
                ScreeningResult.model_used,
                ScreeningResult.llm_provider,
                ScreeningResult.prompt_version,
            )
            .where(ScreeningResult.project_id == project_id, ScreeningResult.stage == "abstract")
            .order_by(ScreeningResult.screened_at.desc())
            .limit(1)
        )
    ).first()
    model = model_row[0] if model_row and model_row[0] else ph("MODEL NAME")
    prompt = model_row[2] if model_row and model_row[2] else ph("PROMPT VERSION")
    if crit is not None:
        n_crit = len(crit.inclusion) + len(crit.exclusion)
        crit_txt = f"{n_crit} eligibility criteria (version {crit.version})"
    else:
        crit_txt = f"{ph('NUMBER')} eligibility criteria"
    paras.append(
        f"Titles and abstracts were screened with LitPrism {LITPRISM_VERSION}, which uses the "
        f"large language model {model} (prompt version {prompt}) to assess each record against "
        f"{crit_txt}. Each judgement is supported by a quotation from the record, and records "
        "the model could not assess confidently were not excluded but kept for a human decision."
    )

    kappa, n_pairs = await _kappa(project_id, db)
    if kappa is not None:
        paras.append(
            f"Before screening, a reviewer judged a pilot sample of {n_pairs} records and "
            f"agreement with the model was Cohen's kappa = {kappa:.2f}."
        )

    # Human oversight
    by_auto, by_human = counts["excluded_by_automation"], counts["excluded_by_human"]
    uncertain_txt = (
        f"{_n(counts['uncertain'])} records the model was uncertain about were decided by a human "
        "reviewer."
    )
    paras.append(
        f"Of the records excluded at title and abstract stage, {_n(by_auto)} were excluded by "
        f"automation and {_n(by_human)} by a human reviewer. {uncertain_txt}"
    )
    if spot.get("enabled") and spot.get("checked", 0) > 0:
        agree = spot["confirmed"] / spot["checked"] * 100
        paras.append(
            f"A random spot-check of {_n(spot['checked'])} of the model's exclusions found "
            f"{_n(spot['overturned'])} wrongly excluded; the reviewer agreed with "
            f"{agree:.0f}% of the model's exclusions."
        )
    else:
        paras.append(
            f"No spot-check of the model's exclusions was completed: {ph('SPOT-CHECK DETAILS')}."
        )

    # Full text
    if counts["fulltext_assessed"] is not None:
        reasons = counts.get("fulltext_excluded_by_reason") or {}
        reason_txt = "; ".join(
            f"{k.replace('_', ' ')} ({_n(v)})" for k, v in sorted(reasons.items())
        ) or ph("EXCLUSION REASONS")
        paras.append(
            f"{_n(counts['reports_sought'])} reports were sought for retrieval and "
            f"{_n(counts['reports_not_retrieved'])} could not be retrieved. "
            f"{_n(counts['fulltext_assessed'])} full texts were assessed and "
            f"{_n(counts['fulltext_excluded'] or 0)} excluded. Reasons for exclusion: "
            f"{reason_txt}. {_n(counts['studies_included'])} studies were included."
        )
    else:
        paras.append(f"Full-text assessment: {ph('FULL-TEXT DETAILS')}.")

    paras.append(
        "Model output was treated as a screening aid; a human reviewer remained responsible "
        "for all final decisions."
    )
    return "\n\n".join(paras), placeholders


async def build_readiness(
    project_id: str, counts: dict, spot: dict, fulltext: dict, stale: int, db: AsyncSession
) -> list[dict]:
    base = f"/projects/{project_id}"
    undetailed = await db.scalar(
        select(func.count())
        .select_from(UploadRecord)
        .where(
            UploadRecord.project_id == project_id,
            (UploadRecord.source_label.is_(None))
            | (UploadRecord.platform.is_(None))
            | (UploadRecord.date_searched.is_(None)),
        )
    )
    undetailed = undetailed or 0
    sample, checked = spot.get("sample_size", 0), spot.get("checked", 0)
    spot_ok = not spot.get("enabled") or checked >= sample
    missing_reason = counts.get("fulltext_excluded_by_reason", {}).get("unspecified", 0)
    awaiting = counts.get("abstract_passed_no_fulltext", 0)
    open_ft = fulltext["pending"] + fulltext["unavailable"] + fulltext["error"]

    def item(key: str, ok: bool, detail: str, url: str) -> dict:
        return {"key": key, "ok": ok, "detail": detail, "fix_url": None if ok else url}

    return [
        item(
            "uncertain_decided",
            counts["uncertain"] == 0 and counts["records_screened"] > 0,
            "Every uncertain article has a human decision."
            if counts["uncertain"] == 0
            else f"{_n(counts['uncertain'])} uncertain articles still need your decision.",
            f"{base}/screening/results",
        ),
        item(
            "spotcheck_complete",
            spot_ok,
            f"Spot-check done ({checked} of {sample})."
            if spot_ok
            else f"{sample - checked} spot-check articles left to check.",
            f"{base}/screening/results?tab=spotcheck",
        ),
        item(
            "fulltext_retrieved",
            open_ft == 0,
            "Every full text is retrieved or marked not retrievable."
            if open_ft == 0
            else f"{_n(open_ft)} full texts are still missing.",
            f"{base}/fulltext",
        ),
        item(
            "fulltext_decided",
            awaiting == 0,
            "Every article that passed abstract screening has a full-text decision."
            if awaiting == 0
            else f"{_n(awaiting)} articles passed abstract screening but have no full-text "
            "decision.",
            f"{base}/fulltext",
        ),
        item(
            "fulltext_reasons",
            missing_reason == 0,
            "Every full-text exclusion has a reason."
            if missing_reason == 0
            else f"{_n(missing_reason)} full-text exclusions have no reason.",
            f"{base}/fulltext",
        ),
        item(
            "no_stale_results",
            stale == 0,
            "No results are out of date with your criteria."
            if stale == 0
            else f"{_n(stale)} results are out of date and need re-screening.",
            f"{base}/screening",
        ),
        item(
            "upload_details",
            undetailed == 0,
            "Every upload has source details."
            if undetailed == 0
            else f"{undetailed} uploads are missing database, platform or date.",
            f"{base}/upload",
        ),
    ]

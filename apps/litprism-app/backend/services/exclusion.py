"""Full-text exclusion reasons: suggestion from criteria hits and PRISMA reason counts."""

from collections.abc import Iterable

from db.models import Article, ScreeningResult
from enums import ExclusionReason
from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.screening import fulltext_candidates_stmt

NOT_RETRIEVABLE = "not_retrievable"
UNSPECIFIED = "unspecified"

# Keyword map over the criterion text; first match wins. Order matters: the more specific
# publication-type / design words come before the generic "patients" / "outcome" ones.
_KEYWORDS: tuple[tuple[tuple[str, ...], ExclusionReason], ...] = (
    (
        ("abstract", "editorial", "letter", "conference", "commentary"),
        ExclusionReason.WRONG_PUBLICATION_TYPE,
    ),
    (("comparator", "placebo", "control"), ExclusionReason.WRONG_COMPARATOR),
    (("design", "rct", "randomi", "trial", "cohort"), ExclusionReason.WRONG_STUDY_DESIGN),
    (("outcome", "endpoint"), ExclusionReason.WRONG_OUTCOME),
    (("intervention", "treatment", "exposure"), ExclusionReason.WRONG_INTERVENTION),
    (
        ("population", "patient", "participant", "adult", "children"),
        ExclusionReason.WRONG_POPULATION,
    ),
    (("language", "english"), ExclusionReason.NOT_IN_LANGUAGE),
)


def _unmet(hit: dict) -> bool:
    """An inclusion criterion that was refuted, or an exclusion criterion that was confirmed."""
    if hit.get("criterion_type") == "inclusion":
        return hit.get("assessment") == "refuted"
    return hit.get("assessment") == "confirmed"


def suggest_reason(criteria_hits: Iterable[dict] | None) -> str | None:
    """Suggest an exclusion reason from the first unmet criterion; None if nothing is unmet."""
    for hit in criteria_hits or []:
        if not _unmet(hit):
            continue
        text = (hit.get("criterion") or "").lower()
        for words, reason in _KEYWORDS:
            if any(w in text for w in words):
                return reason.value
        return ExclusionReason.OTHER.value
    return None


async def fulltext_reason_counts(
    project_id: str, criteria_id: str | None, db: AsyncSession
) -> tuple[int, int, dict[str, int]]:
    """(reports_sought, reports_not_retrieved, excluded_by_reason) for the active criteria.

    reports_sought = fulltext assessed + not retrieved + awaiting a full-text decision.
    """
    sought = not_retrieved = 0
    by_reason: dict[str, int] = {}
    if criteria_id is None:
        return sought, not_retrieved, by_reason

    # Reports sought: every article that passed abstract screening under the active criteria
    # (effective decision include or uncertain), counted once. Not retrievable counts on its own.
    candidates = fulltext_candidates_stmt(project_id, criteria_id).subquery()
    rows = await db.execute(
        select(candidates.c.fulltext_status, func.count()).group_by(candidates.c.fulltext_status)
    )
    for status, n in rows.all():
        sought += n
        if status == NOT_RETRIEVABLE:
            not_retrieved += n

    effective = case(
        (
            ScreeningResult.human_override & ScreeningResult.human_decision.isnot(None),
            ScreeningResult.human_decision,
        ),
        else_=ScreeningResult.decision,
    )
    reason_rows = await db.execute(
        select(
            func.coalesce(ScreeningResult.exclusion_reason, UNSPECIFIED),
            func.count(ScreeningResult.article_id.distinct()),
        )
        .join(Article, Article.id == ScreeningResult.article_id)
        .where(
            ScreeningResult.project_id == project_id,
            ScreeningResult.criteria_id == criteria_id,
            ScreeningResult.stage == "fulltext",
            effective == "exclude",
            or_(Article.fulltext_status.is_(None), Article.fulltext_status != NOT_RETRIEVABLE),
        )
        .group_by(func.coalesce(ScreeningResult.exclusion_reason, UNSPECIFIED))
    )
    by_reason = {r: n for r, n in reason_rows.all()}
    return sought, not_retrieved, by_reason


async def awaiting_fulltext_count(
    project_id: str, criteria_id: str | None, db: AsyncSession
) -> int:
    """Candidates still without a full-text decision (not counting not-retrievable reports)."""
    if criteria_id is None:
        return 0
    assessed = (
        select(ScreeningResult.id)
        .where(
            ScreeningResult.article_id == Article.id,
            ScreeningResult.criteria_id == criteria_id,
            ScreeningResult.stage == "fulltext",
            ScreeningResult.decision != "error",
        )
        .correlate(Article)
        .exists()
    )
    candidates = fulltext_candidates_stmt(project_id, criteria_id).where(
        ~assessed,
        or_(Article.fulltext_status.is_(None), Article.fulltext_status != NOT_RETRIEVABLE),
    )
    return await db.scalar(select(func.count()).select_from(candidates.subquery())) or 0


__all__ = ["awaiting_fulltext_count", "fulltext_reason_counts", "suggest_reason"]

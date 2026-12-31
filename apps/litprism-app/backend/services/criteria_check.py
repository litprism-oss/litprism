"""Criteria check: ask the configured LLM for unclear criteria (one call, paced by the package)."""

from fastapi import HTTPException
from litprism.screen import Criteria, check_criteria
from litprism.screen.criteria_check import CriteriaCheck, SampleArticle
from litprism.screen.llm import DailyQuotaExceeded, is_daily_quota

from services import quota

SAMPLE_COUNT = 5


async def run(
    *,
    review_type: object | None,
    inclusion: list[str],
    exclusion: list[str],
    samples: list[tuple[str, str | None]],
) -> CriteriaCheck:
    """Run the check; the daily limit becomes a plain 429, other failures a plain 502."""
    kwargs = {"review_type": review_type} if review_type is not None else {}
    criteria = Criteria(inclusion=inclusion, exclusion=exclusion, **kwargs)
    sample_models = [SampleArticle(title=t, abstract=a) for t, a in samples]
    try:
        return await check_criteria(None, criteria, sample_models)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        if isinstance(exc, DailyQuotaExceeded) or is_daily_quota(exc):
            from litprism.screen.llm import daily_resume_at

            resume_at = getattr(exc, "resume_at", None) or daily_resume_at(exc)
            raise HTTPException(
                status_code=429,
                detail=f"The AI's daily limit is reached; try again after "
                f"{quota.local_clock(resume_at)}.",
            ) from exc
        raise HTTPException(
            status_code=502,
            detail="The AI could not check the criteria just now. Please try again.",
        ) from exc

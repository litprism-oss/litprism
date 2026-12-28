"""Append-only project activity log (audit trail). Callers commit the session."""

from datetime import UTC, datetime

from db.models import ActivityEvent
from sqlalchemy.ext.asyncio import AsyncSession

PROJECT_CREATED = "project.created"
CRITERIA_SAVED = "criteria.saved"
SEARCH_LOCKED = "search.locked"
UPLOAD_IMPORTED = "upload.imported"
UPLOAD_EDITED = "upload.edited"
SCREENING_STARTED = "screening.started"
SCREENING_PAUSED = "screening.paused"
SCREENING_RESUMED = "screening.resumed"
SCREENING_CANCELLED = "screening.cancelled"
SCREENING_COMPLETED = "screening.completed"
SCREENING_FAILED = "screening.failed"
DECISION_OVERRIDDEN = "decision.overridden"
FULLTEXT_RETRIEVED = "fulltext.retrieved"
FULLTEXT_STATUS_CHANGED = "fulltext.status_changed"
EXPORT_DOWNLOADED = "export.downloaded"
SPOTCHECK_CONFIRMED = "spotcheck.confirmed"
CALIBRATION_STARTED = "calibration.started"
CALIBRATION_COMPLETED = "calibration.completed"

# Filter chips on the Activity page → the kinds each one covers.
KIND_GROUPS: dict[str, tuple[str, ...]] = {
    "overrides": (DECISION_OVERRIDDEN, SPOTCHECK_CONFIRMED),
    "criteria": (CRITERIA_SAVED,),
    "runs": (
        SEARCH_LOCKED,
        UPLOAD_IMPORTED,
        UPLOAD_EDITED,
        SCREENING_STARTED,
        SCREENING_PAUSED,
        SCREENING_RESUMED,
        SCREENING_CANCELLED,
        SCREENING_COMPLETED,
        SCREENING_FAILED,
        FULLTEXT_RETRIEVED,
        FULLTEXT_STATUS_CHANGED,
        CALIBRATION_STARTED,
        CALIBRATION_COMPLETED,
    ),
}


async def record(
    db: AsyncSession,
    project_id: str,
    kind: str,
    summary: str,
    *,
    user_id: str | None = None,
    detail: dict | None = None,
) -> None:
    """Add one event to the caller's session; the caller commits."""
    db.add(
        ActivityEvent(
            project_id=project_id,
            user_id=user_id,
            kind=kind,
            summary=summary,
            detail=detail,
            created_at=datetime.now(UTC),  # sub-second, so same-second events keep their order
        )
    )

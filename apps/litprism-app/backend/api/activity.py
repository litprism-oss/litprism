from datetime import datetime
from typing import Annotated, Literal

from db.engine import get_db
from db.models import ActivityEvent, User
from dependencies import get_owned_project
from fastapi import APIRouter, Depends, HTTPException, Query
from services.activity import KIND_GROUPS
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas import ActivityEventListOut, ActivityEventOut

router = APIRouter(prefix="/projects", tags=["activity"], dependencies=[Depends(get_owned_project)])

DB = Annotated[AsyncSession, Depends(get_db)]


def _initials(name: str | None) -> str | None:
    if not name:
        return None
    base = name.split("@")[0]
    parts = [p for p in base.replace(".", " ").replace("_", " ").split() if p]
    if not parts:
        return None
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


@router.get("/{project_id}/activity", response_model=ActivityEventListOut)
async def list_activity(
    project_id: str,
    db: DB,
    kind: Literal["overrides", "criteria", "runs"] | str | None = Query(default=None),
    before: str | None = Query(default=None, description="Cursor from next_before"),
    limit: int = Query(default=50, ge=1, le=200),
) -> ActivityEventListOut:
    """Newest-first project history. `kind` is a group (overrides, criteria, runs) or an exact
    event kind such as `decision.overridden`. Cursor is `<iso timestamp>|<event id>`."""
    q = (
        select(ActivityEvent, User.display_name, User.email)
        .outerjoin(User, User.id == ActivityEvent.user_id)
        .where(ActivityEvent.project_id == project_id)
    )
    if kind:
        q = q.where(ActivityEvent.kind.in_(KIND_GROUPS.get(kind, (kind,))))
    if before:
        try:
            ts_raw, _, event_id = before.partition("|")
            ts = datetime.fromisoformat(ts_raw.replace(" ", "+"))
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Invalid cursor") from exc
        q = q.where(
            or_(
                ActivityEvent.created_at < ts,
                and_(ActivityEvent.created_at == ts, ActivityEvent.id < event_id),
            )
        )
    rows = (
        await db.execute(
            q.order_by(ActivityEvent.created_at.desc(), ActivityEvent.id.desc()).limit(limit + 1)
        )
    ).all()

    page = rows[:limit]
    items = []
    for ev, display_name, email in page:
        name = display_name or (email.split("@")[0] if email else None)
        items.append(
            ActivityEventOut(
                id=ev.id,
                kind=ev.kind,
                summary=ev.summary,
                detail=ev.detail,
                created_at=ev.created_at,
                user_id=ev.user_id,
                user_name=name,
                user_initials=_initials(display_name or email),
            )
        )
    next_before = None
    if len(rows) > limit:
        last = page[-1][0]
        next_before = f"{last.created_at.isoformat()}|{last.id}"
    return ActivityEventListOut(items=items, next_before=next_before)

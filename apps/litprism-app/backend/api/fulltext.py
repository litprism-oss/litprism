from typing import Annotated

from db.engine import get_db
from db.models import Article
from dependencies import CurrentUser, get_owned_project, require_member
from fastapi import APIRouter, Depends, HTTPException
from services import activity
from services.screening import active_criteria_id, fulltext_candidates_stmt
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from tasks.fulltext import retrieve_fulltext_task

from api.schemas import FulltextStatusOut, FulltextStatusPatch

router = APIRouter(prefix="/projects", tags=["fulltext"], dependencies=[Depends(get_owned_project)])

DB = Annotated[AsyncSession, Depends(get_db)]


@router.post("/{project_id}/fulltext/retrieve", dependencies=[Depends(require_member)])
async def trigger_fulltext_retrieval(
    project_id: str,
    db: DB,
    user: CurrentUser,
) -> dict:
    """Trigger background full-text retrieval for candidates (abstract include/uncertain)."""
    candidates = fulltext_candidates_stmt(project_id, await active_criteria_id(project_id, db))
    result = await db.execute(
        select(func.count()).select_from(
            candidates.where(
                Article.fulltext_text.is_(None), Article.fulltext_status.is_(None)
            ).subquery()
        )
    )
    count = result.scalar()

    if count == 0:
        return {"queued": 0, "message": "No articles need full text retrieval"}

    await activity.record(
        db,
        project_id,
        activity.FULLTEXT_RETRIEVED,
        f"Started full-text retrieval for {count} articles.",
        user_id=user.id,
        detail={"queued": count},
    )
    await db.commit()
    retrieve_fulltext_task.delay(project_id)
    return {"queued": count, "message": f"Retrieval queued for {count} articles"}


@router.get("/{project_id}/fulltext/status")
async def get_fulltext_status(
    project_id: str,
    db: DB,
) -> FulltextStatusOut:
    """Retrieval progress counts for the full-text candidates (abstract include or uncertain)."""
    candidates = fulltext_candidates_stmt(project_id, await active_criteria_id(project_id, db))
    result = await db.execute(candidates)
    articles = result.scalars().all()

    return FulltextStatusOut(
        total=len(articles),
        pending=sum(1 for a in articles if a.fulltext_status == "pending"),
        retrieved=sum(1 for a in articles if a.fulltext_status == "retrieved"),
        unavailable=sum(1 for a in articles if a.fulltext_status == "unavailable"),
        error=sum(1 for a in articles if a.fulltext_status == "error"),
        not_attempted=sum(1 for a in articles if a.fulltext_status is None),
        not_retrievable=sum(1 for a in articles if a.fulltext_status == "not_retrievable"),
    )


@router.patch("/{project_id}/fulltext/{article_id}")
async def set_fulltext_status(
    project_id: str,
    article_id: str,
    body: FulltextStatusPatch,
    db: DB,
    user: CurrentUser,
) -> dict:
    """Mark an article's full text not retrievable, or undo that. Free, so not member-only."""
    article = await db.get(Article, article_id)
    if article is None or article.project_id != project_id:
        raise HTTPException(status_code=404, detail="Article not found")
    title = article.title or "Untitled article"
    if len(title) > 80:
        title = title[:77].rstrip() + "..."
    if body.status == "not_retrievable":
        article.fulltext_status = "not_retrievable"
        summary = f"Marked \u201c{title}\u201d as full text not retrievable."
    else:
        # Undo: never leave "pending" behind (the watchdog would re-dispatch retrieval).
        article.fulltext_status = "retrieved" if article.fulltext_text else None
        summary = f"Restored \u201c{title}\u201d to the full-text queue."
    await activity.record(
        db,
        project_id,
        activity.FULLTEXT_STATUS_CHANGED,
        summary,
        user_id=user.id,
        detail={"article_id": article_id, "status": article.fulltext_status},
    )
    await db.commit()
    return {"article_id": article_id, "fulltext_status": article.fulltext_status}

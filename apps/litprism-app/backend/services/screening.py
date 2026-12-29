import uuid
from datetime import UTC, datetime

from db.models import Article, ScreeningResult
from db.models import Criteria as DBCriteria
from sqlalchemy import Select, case, select
from sqlalchemy.ext.asyncio import AsyncSession

FULLTEXT_CANDIDATE_DECISIONS = ("include", "uncertain")


def effective_decision_expr():
    """SQL expression: the human decision when overridden, else the model's decision."""
    return case(
        (
            ScreeningResult.human_override.is_(True) & ScreeningResult.human_decision.isnot(None),
            ScreeningResult.human_decision,
        ),
        else_=ScreeningResult.decision,
    )


def fulltext_candidates_stmt(project_id: str, criteria_id: str | None) -> Select:
    """
    Articles that go to full text: their effective abstract decision under `criteria_id`
    is include or uncertain (PRISMA 2020 / Cochrane). Error tombstones never count, and an
    article is returned once however many abstract results it has. With no criteria
    there are no candidates.
    """
    stmt = select(Article).where(Article.project_id == project_id)
    if criteria_id is None:
        return stmt.where(Article.id.is_(None))
    passed = (
        select(ScreeningResult.id)
        .where(
            ScreeningResult.article_id == Article.id,
            ScreeningResult.criteria_id == criteria_id,
            ScreeningResult.stage == "abstract",
            effective_decision_expr().in_(FULLTEXT_CANDIDATE_DECISIONS),
        )
        .correlate(Article)
        .exists()
    )
    return stmt.where(passed)


async def active_criteria_id(project_id: str, db: AsyncSession) -> str | None:
    return await db.scalar(
        select(DBCriteria.id)
        .where(DBCriteria.project_id == project_id, DBCriteria.superseded_at.is_(None))
        .order_by(DBCriteria.version.desc())
        .limit(1)
    )


async def get_fulltext_eligible_articles(
    project_id: str,
    db: AsyncSession,
    criteria_id: str | None = None,
) -> list[Article]:
    """
    Returns full-text candidates (abstract include or uncertain under the active criteria)
    that have retrieved full text — the eligible set for full-text screening.

    When criteria_id is given, articles that already have a full-text result
    under that criteria version are excluded, so this doubles as the resume cursor.
    """
    active = criteria_id or await active_criteria_id(project_id, db)
    stmt = (
        fulltext_candidates_stmt(project_id, active)
        .where(Article.fulltext_status == "retrieved")
        .order_by(Article.created_at)
    )
    if criteria_id is not None:
        stmt = stmt.where(
            ~(
                select(ScreeningResult.id)
                .where(ScreeningResult.article_id == Article.id)
                .where(ScreeningResult.criteria_id == criteria_id)
                .where(ScreeningResult.stage == "fulltext")
                .correlate(Article)
                .exists()
            )
        )
    return list((await db.scalars(stmt)).all())


async def get_unscreened_articles(
    project_id: str,
    criteria_id: str,
    db: AsyncSession,
) -> list[Article]:
    """
    Returns Article rows with no ScreeningResult for the given criteria_id.
    Identical for fresh runs and resumes — the DB is the source of truth.
    """
    stmt = (
        select(Article)
        .where(Article.project_id == project_id)
        .where(
            ~(
                select(ScreeningResult.id)
                .where(ScreeningResult.article_id == Article.id)
                .where(ScreeningResult.criteria_id == criteria_id)
                .correlate(Article)
                .exists()
            )
        )
        .order_by(Article.created_at)
    )
    return list((await db.scalars(stmt)).all())


async def insert_result_once(db: AsyncSession, values: dict) -> bool:
    """Insert a screening result unless one already exists for (article, criteria, stage).

    Concurrent chunks and re-dispatched tasks can reach the same article; the unique index
    decides the winner. Returns True only when this call wrote the row. Does not commit.
    """
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from sqlalchemy.dialects.sqlite import insert as sqlite_insert

    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    stmt = (
        insert(ScreeningResult)
        .values(**values)
        .on_conflict_do_nothing(index_elements=["article_id", "criteria_id", "stage"])
    )
    result = await db.execute(stmt)
    return result.rowcount == 1


async def write_tombstone(
    article_id: str,
    project_id: str,
    criteria_id: str,
    cause: str,
    db: AsyncSession,
    screening_run_id: str | None = None,
    stage: str = "abstract",
) -> bool:
    """
    Writes a ScreeningResult tombstone for a persistently failing article.
    decision="error", confidence=0.0. Marks the article as handled
    so it is never re-queued on resume. Returns False if the article already had a result.
    """
    inserted = await insert_result_once(
        db,
        {
            "id": str(uuid.uuid4()),
            "article_id": article_id,
            "project_id": project_id,
            "criteria_id": criteria_id,
            "screening_run_id": screening_run_id,
            "stage": stage,
            "decision": "error",
            "confidence": 0.0,
            "reasoning": f"Screening failed: {cause}",
            "criteria_hits": [],
            "model_used": "error",
            "llm_provider": "error",
            "human_override": False,
            "spotcheck": False,
            "screened_at": datetime.now(UTC),
        },
    )
    await db.commit()
    return inserted

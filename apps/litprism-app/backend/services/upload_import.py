"""Write one import (UploadRecord, articles, join rows) into a project.

Shared by the file upload route and the sample review, so both store records the same way.
"""

from __future__ import annotations

import uuid
from datetime import date

from db.models import Article, DeduplicationLog, UploadArticle, UploadRecord
from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from services.parsers import ParsedArticle


async def write_upload(
    db: AsyncSession,
    project_id: str,
    *,
    upload_id: str,
    filename: str,
    fmt: str,
    record_count: int,
    new_articles: list[ParsedArticle],
    batch_duplicates: list[tuple[str, float, str | None, int]] | None = None,
    duplicate_article_ids: list[str] | None = None,
    source_label: str | None = None,
    search_strategy_used: str | None = None,
    limits_applied: str | None = None,
    platform: str | None = None,
    date_searched: date | None = None,
) -> list[str]:
    """Insert the upload record first (Postgres enforces the foreign keys at insert time),
    then the new articles and the join rows. Returns the new article ids; the caller commits."""
    db.add(
        UploadRecord(
            id=upload_id,
            project_id=project_id,
            search_run_id=None,
            filename=filename,
            format=fmt,
            record_count=record_count,
            source_label=source_label,
            search_strategy_used=search_strategy_used,
            limits_applied=limits_applied,
            platform=platform,
            date_searched=date_searched,
        )
    )
    await db.flush()

    new_article_ids: list[str] = []
    if new_articles:
        rows = []
        for a in new_articles:
            aid = str(uuid.uuid4())
            new_article_ids.append(aid)
            rows.append(
                {
                    "id": aid,
                    "project_id": project_id,
                    "search_run_id": None,
                    "upload_record_id": upload_id,
                    "pmid": a.pmid,
                    "doi": a.doi,
                    "title": a.title,
                    "abstract": a.abstract,
                    "authors": a.authors,
                    "journal": a.journal,
                    "pub_date": a.pub_date,
                    "source": a.source,
                    "upload_format": a.upload_format,
                }
            )
        await db.execute(insert(Article), rows)

        # Duplicates found inside this same file, now that the kept record has an id.
        # PRISMA's "duplicates removed" counts these rows.
        for match_type, score, title, kept_idx in batch_duplicates or []:
            db.add(
                DeduplicationLog(
                    id=str(uuid.uuid4()),
                    project_id=project_id,
                    kept_article_id=new_article_ids[kept_idx],
                    duplicate_article_id=None,
                    duplicate_title=title,
                    match_type=match_type,
                    similarity_score=score,
                )
            )

    all_ids = new_article_ids + (duplicate_article_ids or [])
    if all_ids:
        await db.execute(
            insert(UploadArticle),
            [{"upload_record_id": upload_id, "article_id": aid} for aid in all_ids],
        )
    return new_article_ids

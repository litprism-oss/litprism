import asyncio
import uuid
from datetime import UTC, date, datetime
from typing import Annotated, Any

import httpx
from config import settings
from db.engine import AsyncSessionLocal, get_db
from db.models import (
    Article,
    DeduplicationLog,
    Project,
    ScreeningResult,
    SearchRun,
    SourceQuery,
    UploadArticle,
    UploadRecord,
)
from dependencies import CurrentUser, get_owned_project, get_ws_manager
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from litprism.pubmed.parser import parse_xml
from services import activity
from services.auth import AuthError, authenticate_token, owns_project
from services.pipeline import run_search
from services.query_translator import QueryTranslator
from services.screening import active_criteria_id
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential
from ws import ConnectionManager

from api.schemas import (
    ArticleCountsOut,
    ArticleListOut,
    ArticleOut,
    DuplicateListOut,
    DuplicateOut,
    EnrichmentStatusOut,
    SearchPreviewRequest,
    SearchPreviewResponse,
    SearchPreviewSource,
    SearchRunCreate,
    SearchRunOut,
    SearchRunUpdate,
)

router = APIRouter(tags=["search"], dependencies=[Depends(get_owned_project)])
# The WebSocket can't carry an Authorization header, so it authenticates with a first
# message and lives on its own router (router-level HTTP dependencies don't apply).
ws_router = APIRouter(tags=["search"])

_WS_AUTH_TIMEOUT_SECONDS = 5
_WS_CLOSE_AUTH_FAILED = 4401  # app-defined 4xxx: bad/missing token or not the project owner
_WS_CLOSE_TRY_AGAIN_LATER = 1013

DB = Annotated[AsyncSession, Depends(get_db)]
WS = Annotated[ConnectionManager, Depends(get_ws_manager)]


async def _get_run_or_404(
    run_id: str,
    project_id: str,
    db: AsyncSession,
) -> SearchRun:
    result = await db.execute(
        select(SearchRun)
        .where(SearchRun.id == run_id, SearchRun.project_id == project_id)
        .options(selectinload(SearchRun.source_queries))
    )
    run = result.scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Search run not found")
    return run


async def _run_search_task(
    project_id: str,
    search_run_id: str,
    ws_manager: ConnectionManager,
) -> None:
    """Background task wrapper — opens its own DB session."""
    from tasks.enrichment import enrich_articles_task

    async with AsyncSessionLocal() as db:
        await run_search(project_id, search_run_id, db, ws_manager)

        # Trigger enrichment for any articles without abstracts
        result = await db.execute(
            select(Article.id).where(
                Article.search_run_id == search_run_id,
                Article.abstract.is_(None),
            )
        )
        ids = [row[0] for row in result]
        if ids:
            enrich_articles_task.delay(project_id, ids)


# ---------------------------------------------------------------------------
# Search preview helpers (stateless — no DB writes)
# ---------------------------------------------------------------------------

_PUBMED_ESEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
_PUBMED_EFETCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
_EUROPEPMC_SEARCH = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
_S2_SEARCH = "https://api.semanticscholar.org/graph/v1/paper/search"


async def _preview_pubmed(query: str, api_key: str | None) -> SearchPreviewSource:
    """esearch (count + PMIDs) then efetch (titles) — two calls."""
    try:
        base: dict[str, Any] = {"db": "pubmed", "retmode": "json"}
        if api_key:
            base["api_key"] = api_key

        async with httpx.AsyncClient() as client:
            r = await client.get(
                _PUBMED_ESEARCH,
                params={**base, "term": query, "retmax": 10},
                timeout=15.0,
            )
            r.raise_for_status()
            esearch = r.json().get("esearchresult", {})
            count = int(esearch.get("count", 0))
            pmids: list[str] = esearch.get("idlist", [])[:10]

            if not pmids:
                return SearchPreviewSource(source="pubmed", estimated_count=count, sample_titles=[])

            r2 = await client.get(
                _PUBMED_EFETCH,
                params={**base, "rettype": "xml", "retmode": "xml", "id": ",".join(pmids)},
                timeout=15.0,
            )
            r2.raise_for_status()

        articles = parse_xml(r2.text)
        return SearchPreviewSource(
            source="pubmed",
            estimated_count=count,
            sample_titles=[a.title for a in articles[:10]],
        )
    except httpx.HTTPStatusError as exc:
        msg = (
            "Rate limited — try again in a moment"
            if exc.response.status_code == 429
            else f"HTTP {exc.response.status_code}"
        )
        return SearchPreviewSource(source="pubmed", estimated_count=0, sample_titles=[], error=msg)
    except Exception as exc:
        return SearchPreviewSource(
            source="pubmed", estimated_count=0, sample_titles=[], error=str(exc)
        )


async def _preview_europepmc(query: str) -> SearchPreviewSource:
    """Single search call — hitCount + first 10 titles."""
    try:
        async with httpx.AsyncClient() as client:
            r = await client.get(
                _EUROPEPMC_SEARCH,
                params={
                    "query": query,
                    "pageSize": 10,
                    "cursorMark": "*",
                    "format": "json",
                    "resultType": "core",
                    "synonym": "true",
                },
                timeout=15.0,
            )
            r.raise_for_status()
            data = r.json()

        count: int = data.get("hitCount", 0)
        results: list[dict[str, Any]] = data.get("resultList", {}).get("result", [])
        titles = [item.get("title") or "" for item in results]
        return SearchPreviewSource(source="europepmc", estimated_count=count, sample_titles=titles)
    except httpx.HTTPStatusError as exc:
        msg = (
            "Rate limited — try again in a moment"
            if exc.response.status_code == 429
            else f"HTTP {exc.response.status_code}"
        )
        return SearchPreviewSource(
            source="europepmc", estimated_count=0, sample_titles=[], error=msg
        )
    except Exception as exc:
        return SearchPreviewSource(
            source="europepmc", estimated_count=0, sample_titles=[], error=str(exc)
        )


def _is_s2_rate_limited(exc: BaseException) -> bool:
    return isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code == 429


@retry(
    retry=retry_if_exception(_is_s2_rate_limited),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    stop=stop_after_attempt(3),
    reraise=True,
)
async def _fetch_s2_preview(query: str, headers: dict[str, str]) -> dict[str, Any]:
    async with httpx.AsyncClient() as client:
        r = await client.get(
            _S2_SEARCH,
            params={"query": query, "fields": "title", "limit": 10, "offset": 0},
            headers=headers,
            timeout=15.0,
        )
        r.raise_for_status()
        return r.json()


async def _preview_semanticscholar(query: str, api_key: str | None) -> SearchPreviewSource:
    """Single search call with retry on 429 — total + first 10 titles."""
    try:
        headers: dict[str, str] = {}
        if api_key:
            headers["x-api-key"] = api_key

        data = await _fetch_s2_preview(query, headers)

        count = data.get("total", 0)
        results: list[dict[str, Any]] = data.get("data") or []
        titles = [p.get("title") or "" for p in results]
        return SearchPreviewSource(
            source="semanticscholar", estimated_count=count, sample_titles=titles
        )
    except httpx.HTTPStatusError as exc:
        msg = (
            "Rate limited — try again in a moment"
            if exc.response.status_code == 429
            else f"HTTP {exc.response.status_code}"
        )
        return SearchPreviewSource(
            source="semanticscholar", estimated_count=0, sample_titles=[], error=msg
        )
    except Exception as exc:
        return SearchPreviewSource(
            source="semanticscholar", estimated_count=0, sample_titles=[], error=str(exc)
        )


# ---------------------------------------------------------------------------
# Search preview endpoint
# ---------------------------------------------------------------------------


@router.post(
    "/projects/{project_id}/search-runs/preview",
    response_model=SearchPreviewResponse,
)
async def preview_search(
    project_id: str,
    body: SearchPreviewRequest,
    db: DB,
) -> SearchPreviewResponse:
    """Stateless search preview — no DB writes.

    Translates the query for each requested source, fetches a count and up to
    10 sample titles from each source concurrently, and returns the aggregated
    result.  Per-source errors are captured on SearchPreviewSource.error so a
    single failing source never fails the whole response.
    """
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    _translators = {
        "pubmed": QueryTranslator.to_pubmed,
        "europepmc": QueryTranslator.to_europepmc,
        "semanticscholar": QueryTranslator.to_semantic_scholar,
    }

    query_translations: dict[str, str] = {
        src: _translators[src](body.query_final) for src in body.sources if src in _translators
    }

    async def _task_for(source: str) -> SearchPreviewSource:
        translated = query_translations.get(source, body.query_final)
        if source == "pubmed":
            return await _preview_pubmed(translated, settings.pubmed_api_key or None)
        if source == "europepmc":
            return await _preview_europepmc(translated)
        if source == "semanticscholar":
            return await _preview_semanticscholar(
                translated, settings.semantic_scholar_api_key or None
            )
        return SearchPreviewSource(
            source=source, estimated_count=0, sample_titles=[], error=f"Unknown source: {source}"
        )

    source_results: list[SearchPreviewSource] = list(
        await asyncio.gather(*[_task_for(src) for src in body.sources])
    )

    total_estimated = sum(r.estimated_count for r in source_results if r.error is None)

    return SearchPreviewResponse(
        total_estimated=total_estimated,
        sources=source_results,
        query_translations=query_translations,
    )


# ---------------------------------------------------------------------------
# Search run CRUD
# ---------------------------------------------------------------------------


@router.post(
    "/projects/{project_id}/search-runs",
    response_model=SearchRunOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_search_run(
    project_id: str,
    body: SearchRunCreate,
    db: DB,
) -> SearchRun:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    run = SearchRun(
        id=str(uuid.uuid4()),
        project_id=project_id,
        review_type=body.review_type,
        query_natural=body.query_natural,
        query_final=body.query_final,
        filters=body.filters,
        status="draft",
    )
    db.add(run)
    await db.commit()

    result = await db.execute(
        select(SearchRun)
        .where(SearchRun.id == run.id)
        .options(selectinload(SearchRun.source_queries))
    )
    return result.scalar_one()


@router.get("/projects/{project_id}/search-runs", response_model=list[SearchRunOut])
async def list_search_runs(project_id: str, db: DB) -> list[SearchRun]:
    project = await db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    result = await db.execute(
        select(SearchRun)
        .where(SearchRun.project_id == project_id)
        .options(selectinload(SearchRun.source_queries))
        .order_by(SearchRun.created_at)
    )
    return list(result.scalars().all())


@router.get("/projects/{project_id}/search-runs/{run_id}", response_model=SearchRunOut)
async def get_search_run(project_id: str, run_id: str, db: DB) -> SearchRun:
    return await _get_run_or_404(run_id, project_id, db)


@router.patch("/projects/{project_id}/search-runs/{run_id}", response_model=SearchRunOut)
async def update_search_run(
    project_id: str,
    run_id: str,
    body: SearchRunUpdate,
    db: DB,
) -> SearchRun:
    run = await _get_run_or_404(run_id, project_id, db)
    if run.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot update search run with status '{run.status}'",
        )
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(run, field, value)
    await db.commit()

    result = await db.execute(
        select(SearchRun)
        .where(SearchRun.id == run_id)
        .options(selectinload(SearchRun.source_queries))
    )
    return result.scalar_one()


# ---------------------------------------------------------------------------
# Execute
# ---------------------------------------------------------------------------


@router.post(
    "/projects/{project_id}/search-runs/{run_id}/execute",
    response_model=SearchRunOut,
    status_code=status.HTTP_202_ACCEPTED,
)
async def execute_search_run(
    project_id: str,
    run_id: str,
    background_tasks: BackgroundTasks,
    db: DB,
    ws_manager: WS,
    user: CurrentUser,
) -> SearchRun:
    run = await _get_run_or_404(run_id, project_id, db)
    if run.status != "draft":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot execute search run with status '{run.status}'",
        )

    run.status = "locked"
    run.locked_at = datetime.now(UTC)
    await activity.record(
        db,
        project_id,
        activity.SEARCH_LOCKED,
        "Locked the search and started running it.",
        user_id=user.id,
        detail={"run_id": run_id, "sources": run.sources},
    )
    await db.flush()
    await db.commit()

    background_tasks.add_task(_run_search_task, project_id, run_id, ws_manager)

    result = await db.execute(
        select(SearchRun)
        .where(SearchRun.id == run_id)
        .options(selectinload(SearchRun.source_queries))
    )
    return result.scalar_one()


# ---------------------------------------------------------------------------
# Articles list
# ---------------------------------------------------------------------------


@router.get("/projects/{project_id}/articles", response_model=ArticleListOut)
async def list_project_articles(
    project_id: str,
    db: DB,
    source_query_id: str | None = Query(None),
    upload_record_id: str | None = Query(None),
    enrichment_status: str | None = Query(None),
    missing: str | None = Query(None),
    view: str = Query("kept", pattern="^(kept|no_abstract|not_screened)$"),
    q: str | None = Query(None),
    source: str | None = Query(None),
    year: int | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> ArticleListOut:
    filters = [Article.project_id == project_id]
    active_id = await active_criteria_id(project_id, db)
    filters.extend(_view_filters(project_id, view, active_id))
    if q and q.strip():
        like = f"%{q.strip().lower()}%"
        filters.append(
            func.lower(Article.title).like(like)
            | func.lower(func.coalesce(Article.abstract, "")).like(like)
        )
    if source:
        filters.append(Article.source == source)
    if year:
        start, end = date(year, 1, 1), date(year, 12, 31)
        filters.append(Article.pub_date.between(start, end))

    if source_query_id:
        sq_result = await db.execute(select(SourceQuery).where(SourceQuery.id == source_query_id))
        sq = sq_result.scalar_one_or_none()
        if sq is None:
            raise HTTPException(status_code=404, detail="Source query not found")
        filters.append(Article.search_run_id == sq.search_run_id)
        filters.append(Article.source == sq.source)
    elif upload_record_id:
        ur_result = await db.execute(
            select(UploadRecord).where(UploadRecord.id == upload_record_id)
        )
        if ur_result.scalar_one_or_none() is None:
            raise HTTPException(status_code=404, detail="Upload record not found")
        linked_ids = (
            (
                await db.execute(
                    select(UploadArticle.article_id).where(
                        UploadArticle.upload_record_id == upload_record_id
                    )
                )
            )
            .scalars()
            .all()
        )
        if linked_ids:
            filters.append(Article.id.in_(linked_ids))
        else:
            # Legacy upload (pre-join-table): fall back to all uploaded articles in project
            filters.append(Article.source == "upload")

    if enrichment_status:
        filters.append(Article.enrichment_status == enrichment_status)

    if missing == "doi":
        filters.append(Article.doi.is_(None))
    elif missing == "title":
        filters.append(Article.title.is_(None))
    elif missing == "authors":
        filters.append(func.json_array_length(Article.authors) == 0)

    offset = (page - 1) * page_size
    total: int = (await db.execute(select(func.count(Article.id)).where(*filters))).scalar_one()
    items = list(
        (
            await db.execute(
                select(Article)
                .where(*filters)
                .order_by(Article.created_at)
                .offset(offset)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )

    decisions = await _latest_decisions(db, [a.id for a in items], active_id)
    out_items = []
    for a in items:
        out = ArticleOut.model_validate(a)
        out.decision = decisions.get(a.id)
        out_items.append(out)

    return ArticleListOut(items=out_items, total=total, page=page, page_size=page_size)


def _view_filters(project_id: str, view: str, criteria_id: str | None) -> list[Any]:
    """Extra WHERE clauses for the article tabs (kept = every article still in the project)."""
    if view == "no_abstract":
        return [Article.abstract.is_(None) | (func.trim(Article.abstract) == "")]
    if view == "not_screened":
        # Same meaning as get_unscreened_articles(): no result under the active criteria,
        # and an error tombstone does not count as screened. No criteria: nothing is screened.
        if criteria_id is None:
            return []
        screened = select(ScreeningResult.article_id).where(
            ScreeningResult.project_id == project_id,
            ScreeningResult.criteria_id == criteria_id,
            ScreeningResult.decision != "error",
        )
        return [Article.id.not_in(screened)]
    return []


async def _latest_decisions(
    db: AsyncSession, article_ids: list[str], criteria_id: str | None
) -> dict[str, str]:
    """Latest decision per article under the active criteria; none without criteria."""
    if not article_ids or criteria_id is None:
        return {}
    rows = await db.execute(
        select(ScreeningResult)
        .where(
            ScreeningResult.article_id.in_(article_ids),
            ScreeningResult.criteria_id == criteria_id,
            ScreeningResult.decision != "error",
        )
        .order_by(ScreeningResult.screened_at)
    )
    out: dict[str, str] = {}
    for r in rows.scalars():  # later rows overwrite earlier ones
        out[r.article_id] = (
            r.human_decision if r.human_override and r.human_decision else r.decision
        )
    return out


@router.get("/projects/{project_id}/articles/counts", response_model=ArticleCountsOut)
async def article_counts(project_id: str, db: DB) -> ArticleCountsOut:
    active_id = await active_criteria_id(project_id, db)

    async def count(view: str) -> int:
        stmt = select(func.count(Article.id)).where(
            Article.project_id == project_id, *_view_filters(project_id, view, active_id)
        )
        return (await db.execute(stmt)).scalar_one()

    duplicates = (
        await db.execute(
            select(func.count(DeduplicationLog.id)).where(DeduplicationLog.project_id == project_id)
        )
    ).scalar_one()
    return ArticleCountsOut(
        kept=await count("kept"),
        duplicates=duplicates,
        no_abstract=await count("no_abstract"),
        not_screened=await count("not_screened"),
    )


@router.get("/projects/{project_id}/duplicates", response_model=DuplicateListOut)
async def list_duplicates(
    project_id: str,
    db: DB,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> DuplicateListOut:
    where = DeduplicationLog.project_id == project_id
    total = (await db.execute(select(func.count(DeduplicationLog.id)).where(where))).scalar_one()
    rows = await db.execute(
        select(DeduplicationLog, Article.title)
        .join(Article, Article.id == DeduplicationLog.kept_article_id)
        .where(where)
        .order_by(DeduplicationLog.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [
        DuplicateOut(
            id=log.id,
            duplicate_title=log.duplicate_title,
            kept_article_id=log.kept_article_id,
            kept_title=kept_title,
            match_type=log.match_type,
            similarity_score=log.similarity_score,
        )
        for log, kept_title in rows.all()
    ]
    return DuplicateListOut(items=items, total=total, page=page, page_size=page_size)


@router.get(
    "/projects/{project_id}/search-runs/{run_id}/articles",
    response_model=ArticleListOut,
)
async def list_search_run_articles(
    project_id: str,
    run_id: str,
    db: DB,
    page: int = 1,
    page_size: int = 50,
) -> ArticleListOut:
    await _get_run_or_404(run_id, project_id, db)

    offset = (page - 1) * page_size

    total_result = await db.execute(
        select(func.count(Article.id)).where(Article.search_run_id == run_id)
    )
    total: int = total_result.scalar_one()

    items_result = await db.execute(
        select(Article)
        .where(Article.search_run_id == run_id)
        .order_by(Article.created_at)
        .offset(offset)
        .limit(page_size)
    )
    items = list(items_result.scalars().all())

    return ArticleListOut(
        items=[ArticleOut.model_validate(a) for a in items],
        total=total,
        page=page,
        page_size=page_size,
    )


# ---------------------------------------------------------------------------
# Enrichment status
# ---------------------------------------------------------------------------


@router.get("/projects/{project_id}/enrichment/status", response_model=EnrichmentStatusOut)
async def get_enrichment_status(
    project_id: str,
    db: DB,
    upload_record_id: str | None = Query(None),
) -> EnrichmentStatusOut:
    """Enrichment progress counts for the quality banner."""
    from sqlalchemy import case

    # Articles with no abstract and no terminal status are implicitly pending
    # (queued but Celery hasn't started yet)
    implicitly_pending = Article.abstract.is_(None) & Article.enrichment_status.is_(None)
    query = select(
        func.count(Article.id).label("total"),
        func.sum(
            case(
                (
                    (Article.enrichment_status == "pending") | implicitly_pending,
                    1,
                ),
                else_=0,
            )
        ).label("pending"),
        func.sum(case((Article.enrichment_status == "enriched", 1), else_=0)).label("enriched"),
        func.sum(case((Article.enrichment_status == "not_found", 1), else_=0)).label("not_found"),
        func.sum(case((Article.enrichment_status == "skipped", 1), else_=0)).label("skipped"),
        func.sum(case((Article.abstract.isnot(None), 1), else_=0)).label("has_abstract"),
        func.sum(case((Article.title.isnot(None), 1), else_=0)).label("has_title"),
        func.sum(case((Article.doi.isnot(None), 1), else_=0)).label("has_doi"),
        func.sum(case((func.json_array_length(Article.authors) > 0, 1), else_=0)).label(
            "has_authors"
        ),
    ).where(Article.project_id == project_id)

    if upload_record_id:
        from db.models import UploadArticle

        linked = select(UploadArticle.article_id).where(
            UploadArticle.upload_record_id == upload_record_id
        )
        query = query.where(Article.id.in_(linked))

    row = (await db.execute(query)).one()
    return EnrichmentStatusOut(
        total=row.total or 0,
        pending=row.pending or 0,
        enriched=row.enriched or 0,
        not_found=row.not_found or 0,
        skipped=row.skipped or 0,
        has_abstract=row.has_abstract or 0,
        has_title=row.has_title or 0,
        has_doi=row.has_doi or 0,
        has_authors=row.has_authors or 0,
    )


# ---------------------------------------------------------------------------
# WebSocket
# ---------------------------------------------------------------------------


async def _receive_token(ws: WebSocket) -> str | None:
    """First client message must be {"token": "<access token>"}; None if absent."""
    try:
        message = await asyncio.wait_for(ws.receive_json(), timeout=_WS_AUTH_TIMEOUT_SECONDS)
    except TimeoutError:
        return None
    token = message.get("token") if isinstance(message, dict) else None
    return token if isinstance(token, str) else None


@ws_router.websocket("/ws/{project_id}")
async def websocket_search_progress(
    project_id: str,
    ws: WebSocket,
    manager: WS,
    db: DB,
) -> None:
    await ws.accept()
    try:
        token = None if settings.auth_disabled else await _receive_token(ws)
        user = await authenticate_token(token, db)
        if not await owns_project(db, project_id, user.id):
            raise AuthError("Project not found", status.HTTP_404_NOT_FOUND)
    except AuthError as exc:
        code = _WS_CLOSE_TRY_AGAIN_LATER if exc.status_code == 503 else _WS_CLOSE_AUTH_FAILED
        await ws.close(code=code)
        return
    except (ValueError, KeyError):  # not JSON, or a binary frame
        await ws.close(code=_WS_CLOSE_AUTH_FAILED)
        return
    except WebSocketDisconnect:
        return
    finally:
        # Don't hold a pooled DB connection for the lifetime of the socket.
        await db.close()

    manager.register(project_id, ws)
    try:
        while True:
            await ws.receive_text()  # keep-alive; server pushes events
    except WebSocketDisconnect:
        manager.disconnect(project_id, ws)

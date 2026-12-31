import asyncio
import contextlib
import logging
from contextlib import asynccontextmanager

from api.activity import router as activity_router
from api.benchmarks import router as benchmarks_router
from api.calibration import router as calibration_router
from api.chat import router as chat_router
from api.criteria import router as criteria_router
from api.export import router as export_router
from api.fulltext import router as fulltext_router
from api.me import router as me_router
from api.notifications import router as notifications_router
from api.projects import router as projects_router
from api.screening import router as screening_router
from api.search import router as search_router
from api.search import ws_router as search_ws_router
from api.tasks import router as tasks_router
from api.upload import router as upload_router
from config import settings
from db.engine import AsyncSessionLocal, engine
from db.models import Base
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from services.auth import check_auth_config
from services.benchmarks import seed_datasets
from services.event_bridge import run_bridge
from ws import ws_manager


@asynccontextmanager
async def lifespan(app: FastAPI):  # type: ignore[type-arg]
    check_auth_config()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        async with AsyncSessionLocal() as db:
            await seed_datasets(db)
    except Exception:  # noqa: BLE001 - the benchmarks are optional; never keep the API down
        logging.getLogger(__name__).exception("Could not seed the benchmark datasets")
    # Benchmark previews and any in-API AI call share the workers' per-minute budget.
    from services.rate_limit import install_rate_limiter

    install_rate_limiter()
    # Forwards screening progress published by the Celery worker to this project's sockets.
    bridge = asyncio.create_task(run_bridge(ws_manager, settings.celery_broker_url))
    try:
        yield
    finally:
        bridge.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await bridge
    await engine.dispose()


app = FastAPI(title="LitPrism API", version="0.1.0", lifespan=lifespan)

app.add_middleware(CORSMiddleware, **settings.cors_kwargs)

app.include_router(me_router)
app.include_router(notifications_router)
app.include_router(tasks_router)
app.include_router(projects_router)
app.include_router(criteria_router)
app.include_router(search_router)
app.include_router(search_ws_router)
app.include_router(screening_router)
app.include_router(upload_router)
app.include_router(export_router)
app.include_router(fulltext_router)
app.include_router(activity_router)
app.include_router(calibration_router)
app.include_router(chat_router)
app.include_router(benchmarks_router)

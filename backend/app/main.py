"""FastAPI application factory."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.adapters.gateway import get_gateway
from app.api.v1.routes import router
from app.core.config import get_settings
from app.core.db import SessionDep, get_engine, get_sessionmaker
from app.core.errors import AppError, install_error_handlers
from app.core.logging import configure_logging, install_request_middleware
from app.repositories.evidence import active_creators
from app.services.orchestrator.planner import empty_pool_message
from app.services.trend_scout.service import forecast_slugs

log = structlog.get_logger()


async def warm_up() -> None:
    """Load models and forecasts before the first visitor, so nobody waits for a cold start."""
    settings = get_settings()
    if "local" not in (settings.intel_adapter, settings.auditor_adapter):
        return
    try:
        async with get_sessionmaker()() as session:
            creators = await active_creators(session, simulated=settings.intel_adapter == "mock")
            ids = [c.creator_id for c in creators]
            slugs = [c.primary_topic_slug for c in creators]
            await forecast_slugs(session, slugs, date.today(), 4)
        gateway = get_gateway()
        await asyncio.gather(gateway.intel.predict(ids), gateway.auditor.assess("warm up", [], ids))
        log.info("warm_up_done", creators=len(ids))
    except Exception as exc:  # Never block startup; the first request reports the real problem.
        log.warning("warm_up_failed", error=type(exc).__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    task = asyncio.create_task(warm_up())
    yield
    task.cancel()
    await get_engine().dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    app = FastAPI(title="LeftRight API", version="1.0.0", lifespan=lifespan)
    install_error_handlers(app)
    install_request_middleware(app)
    # A plan over a real pool is ~800 KB of JSON. Event streams are left uncompressed.
    app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=5)
    app.add_middleware(  # Outermost, so error responses also carry CORS headers.
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Demo-Workspace-Key", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    app.include_router(router, prefix=settings.api_prefix)

    @app.get("/health", tags=["ops"], operation_id="health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ready", tags=["ops"], operation_id="ready")
    async def ready(session: SessionDep) -> dict[str, str]:
        # Count only creators this mode can plan with: demo and real ones are never mixed.
        simulated = settings.intel_adapter == "mock"
        creators = await session.scalar(
            text("SELECT count(*) FROM creators WHERE is_active AND is_simulated = :s"),
            {"s": simulated},
        )
        if not creators:
            raise AppError(503, "NOT_READY", empty_pool_message(simulated))
        return {
            "status": "ready",
            "creators": str(creators),
            "intel_adapter": settings.intel_adapter,
            "auditor_adapter": settings.auditor_adapter,
        }

    if settings.site_dir:  # Last, so it never hides an API route.
        app.mount("/", StaticFiles(directory=settings.site_dir, html=True), name="site")

    return app


app = create_app()

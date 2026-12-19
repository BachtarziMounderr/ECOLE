"""FastAPI application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import get_settings
from app.core.db import dispose_engine
from app.core.errors import install_error_handlers
from app.core.health import router as health_router
from app.core.jobs import close_jobs
from app.core.logging import configure_logging
from app.core.middleware import CsrfMiddleware, RequestIdMiddleware
from app.core.redis import close_redis
from app.modules.communication.router import router as communication_router
from app.modules.content.router import content_router, learn_router, library_router
from app.modules.identity.router import auth_router, me_router
from app.modules.learning.router import router as learning_router
from app.modules.memory.router import router as memory_router
from app.modules.notifications.router import router as notifications_router
from app.modules.offline.router import router as offline_router
from app.modules.platform.router import platform_router
from app.modules.progress.router import history_router
from app.modules.progress.router import router as progress_router
from app.modules.school.router import join_router, school_router, teach_router


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await dispose_engine()
    await close_redis()
    await close_jobs()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, json=settings.is_production)
    app = FastAPI(
        title=f"{settings.app_name} API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None if settings.is_production else "/api/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/api/openapi.json",
    )
    install_error_handlers(app)
    app.add_middleware(CsrfMiddleware)
    app.add_middleware(RequestIdMiddleware)  # outermost: runs first
    app.include_router(health_router, prefix="/api")
    for router in (
        auth_router,
        me_router,
        join_router,
        platform_router,
        school_router,
        teach_router,
        content_router,
        library_router,
        learn_router,
        learning_router,
        memory_router,
        communication_router,
        progress_router,
        history_router,
        notifications_router,
        offline_router,
    ):
        app.include_router(router, prefix="/api/v1")
    return app


app = create_app()

"""Integration fixtures: HTTP client with CSRF handling, owner DB access for setup/cleanup."""

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings
from app.core.middleware import CSRF_COOKIE, CSRF_HEADER
from app.core.redis import get_redis
from app.integrations.email.sender import get_memory_outbox
from app.integrations.storage import MemoryStorage, get_storage
from app.main import create_app

REFERENCE_TABLES = {"languages", "cefr_levels", "platform_settings", "alembic_version"}


@pytest.fixture(scope="session")
async def owner_engine() -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(get_settings().migration_database_url)
    yield engine
    await engine.dispose()


@pytest.fixture
async def owner_db(owner_engine: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """Table-owner session (RLS not applied): test setup and assertions only."""
    async with async_sessionmaker(owner_engine, expire_on_commit=False)() as session:
        yield session


@pytest.fixture(scope="module")
async def app_engine() -> AsyncIterator[AsyncEngine]:
    """Connects as the application role (NOBYPASSRLS), to test policies directly."""
    engine = create_async_engine(str(get_settings().database_url))
    yield engine
    await engine.dispose()


@pytest.fixture(autouse=True)
async def _clean_state(owner_engine: AsyncEngine) -> AsyncIterator[None]:
    yield
    async with owner_engine.begin() as conn:
        rows = await conn.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        )
        tables = [r[0] for r in rows if r[0] not in REFERENCE_TABLES]
        if tables:
            await conn.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))
    await get_redis().flushdb()
    get_memory_outbox().outbox.clear()
    storage = get_storage()
    if isinstance(storage, MemoryStorage):
        storage.objects.clear()


def _add_csrf(client: AsyncClient):  # type: ignore[no-untyped-def]
    async def hook(request: Request) -> None:
        token = client.cookies.get(CSRF_COOKIE)
        if token and request.method not in ("GET", "HEAD", "OPTIONS"):
            request.headers[CSRF_HEADER] = token

    return hook


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="https://testserver") as c:
        c.event_hooks["request"] = [_add_csrf(c)]
        yield c


@pytest.fixture
async def other_client() -> AsyncIterator[AsyncClient]:
    """A second, independent browser (separate cookie jar)."""
    app = create_app()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="https://testserver") as c:
        c.event_hooks["request"] = [_add_csrf(c)]
        yield c

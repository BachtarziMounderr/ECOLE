"""Async SQLAlchemy engine, session factory and the request-scoped session dependency."""

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings
from app.core.rls import set_rls_context

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    global _engine, _session_factory
    if _engine is None:
        _engine = create_async_engine(
            str(get_settings().database_url), pool_pre_ping=True, pool_size=10, max_overflow=10
        )
        _session_factory = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


_accounting_factory: async_sessionmaker[AsyncSession] | None = None


def get_accounting_session_factory() -> async_sessionmaker[AsyncSession]:
    """A small separate pool for writes that must survive the request transaction (AI usage
    accounting): taking them from the request pool while a request holds its own connection
    could starve it (security review, Phase 11)."""
    global _accounting_factory
    if _accounting_factory is None:
        engine = create_async_engine(
            str(get_settings().database_url),
            pool_pre_ping=True,
            pool_size=2,
            max_overflow=3,
            pool_timeout=10,
        )
        _accounting_factory = async_sessionmaker(engine, expire_on_commit=False)
    return _accounting_factory


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    get_engine()
    assert _session_factory is not None
    return _session_factory


async def get_db() -> AsyncIterator[AsyncSession]:
    """One transaction per request. RLS starts as 'anonymous' (sees nothing tenant-scoped);
    the authenticated principal dependency switches the context. Commit on success."""
    session = get_session_factory()()
    try:
        await set_rls_context(session, role="anonymous")
        yield session
        await session.commit()
    except BaseException:
        await session.rollback()
        raise
    finally:
        await session.close()


async def dispose_engine() -> None:
    global _engine, _session_factory, _accounting_factory
    if _engine is not None:
        await _engine.dispose()
    if _accounting_factory is not None:
        await _accounting_factory.kw["bind"].dispose()
    _engine = None
    _session_factory = None
    _accounting_factory = None

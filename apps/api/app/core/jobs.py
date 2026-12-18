"""Background job queue (arq on Redis). Enqueue only AFTER the triggering transaction has
committed: the worker reads the database in its own transaction."""

from typing import Any

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings

from app.core.config import get_settings

_pool: ArqRedis | None = None


async def _get_pool() -> ArqRedis:
    global _pool
    if _pool is None:
        _pool = await create_pool(RedisSettings.from_dsn(str(get_settings().redis_url)))
    return _pool


async def enqueue(function: str, *args: Any) -> None:
    await (await _get_pool()).enqueue_job(function, *args)


async def close_jobs() -> None:
    global _pool
    if _pool is not None:
        await _pool.aclose()
    _pool = None

"""Fixed-window rate limiting in Redis (API_SPEC §1.6)."""

import hashlib

from app.core.errors import AppError
from app.core.redis import get_redis


def hash_identifier(value: str) -> str:
    """Never store raw IPs/e-mails in Redis keys or logs."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:32]


async def hit(bucket: str, identifier: str, *, limit: int, window_seconds: int) -> None:
    """Count one hit; raise 429 with Retry-After when the window budget is exhausted."""
    key = f"rl:{bucket}:{hash_identifier(identifier)}"
    redis = get_redis()
    # SET NX EX first: the window always carries an expiry, even if the process dies mid-way.
    pipe = redis.pipeline(transaction=True)
    pipe.set(key, 0, ex=window_seconds, nx=True)
    pipe.incr(key)
    _, count = await pipe.execute()
    if count > limit:
        ttl = await redis.ttl(key)
        raise AppError(
            429,
            "rate_limited",
            "Trop de tentatives. Réessayez plus tard.",
            headers={"Retry-After": str(max(ttl, 1))},
        )


async def check(bucket: str, identifier: str, *, limit: int) -> None:
    """Raise 429 if the bucket is already exhausted, without counting a hit."""
    key = f"rl:{bucket}:{hash_identifier(identifier)}"
    redis = get_redis()
    count = int(await redis.get(key) or 0)
    if count >= limit:
        ttl = await redis.ttl(key)
        raise AppError(
            429,
            "rate_limited",
            "Trop de tentatives. Réessayez plus tard.",
            headers={"Retry-After": str(max(ttl, 1))},
        )


async def reset(bucket: str, identifier: str) -> None:
    await get_redis().delete(f"rl:{bucket}:{hash_identifier(identifier)}")

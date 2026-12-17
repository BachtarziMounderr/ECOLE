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
    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, window_seconds)
    if count > limit:
        ttl = await redis.ttl(key)
        raise AppError(
            429,
            "rate_limited",
            "Trop de tentatives. Réessayez plus tard.",
            headers={"Retry-After": str(max(ttl, 1))},
        )


async def reset(bucket: str, identifier: str) -> None:
    await get_redis().delete(f"rl:{bucket}:{hash_identifier(identifier)}")

"""Injectable clock: business code never calls datetime.now() directly."""

from datetime import UTC, datetime


def utcnow() -> datetime:
    return datetime.now(UTC)

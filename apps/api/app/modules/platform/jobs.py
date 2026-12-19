"""Platform background jobs: audit log retention (REQ-PRIV-003, DEC-042, DEC-081)."""

from datetime import datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.core.db import get_session_factory
from app.core.rls import set_rls_context
from app.modules.platform.settings_store import load_pedagogy_settings


def months_before(now: datetime, months: int) -> datetime:
    """The same instant `months` calendar months earlier (day clamped to the month's end)."""
    index = now.year * 12 + now.month - 1 - months
    year, month = divmod(index, 12)
    month += 1
    days = [
        31,
        29 if year % 4 == 0 and (year % 100 or year % 400 == 0) else 28,
        31,
        30,
        31,
        30,
        31,
        31,
        30,
        31,
        30,
        31,
    ][month - 1]
    return now.replace(year=year, month=month, day=min(now.day, days))


async def purge_audit(session: AsyncSession, now: datetime) -> int:
    """Deletes the audit entries older than the retention window, through the only function
    allowed to (the app role has no DELETE on the append-only table)."""
    months = (await load_pedagogy_settings(session)).audit_retention_months
    removed = await session.scalar(
        text("SELECT purge_audit_logs(:before)"), {"before": months_before(now, months)}
    )
    return int(removed or 0)


async def purge_audit_logs(_ctx: dict[str, Any]) -> int:
    async with get_session_factory()() as session, session.begin():
        await set_rls_context(session, role="system")
        return await purge_audit(session, utcnow())

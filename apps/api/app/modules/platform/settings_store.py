"""Typed access to platform_settings (thresholds and windows are never hard-coded)."""

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.platform.models import PlatformSetting


@dataclass(frozen=True)
class PedagogySettings:
    lesson_pass_threshold: float = 70
    level_up_threshold: float = 90
    level_down_threshold: float = 50
    level_window_lessons: int = 5
    level_window_conversations: int = 3
    # Accepted "reinforce the lower level" (DEC-012): how long it lasts.
    level_reinforcement_days: int = 14
    # Teacher follow-up (§30): a student with no Parcours 1 activity for this long is flagged.
    follow_inactive_days: int = 14
    bridge_lookback_days: int = 14
    ai_daily_messages_per_user: int = 60
    conversation_retention_months: int = 12
    # Audit log retention (REQ-PRIV-003): entries older than this are purged nightly.
    audit_retention_months: int = 12
    # Placement test (§19, DEC-070): success rate of a block to move up / down a level.
    placement_up_threshold: float = 70
    placement_down_threshold: float = 50
    # Daily review queue per language (SRS_ALGORITHM §4, §11).
    srs_daily_new_limit: int = 10
    srs_daily_review_limit: int = 100


async def load_raw_settings(session: AsyncSession) -> dict[str, Any]:
    rows = await session.execute(select(PlatformSetting.key, PlatformSetting.value))
    return {k: v for k, v in rows.all()}


async def load_pedagogy_settings(session: AsyncSession) -> PedagogySettings:
    raw = await load_raw_settings(session)
    defaults = PedagogySettings()
    values = {
        field: type(getattr(defaults, field))(raw[field])
        for field in PedagogySettings.__dataclass_fields__
        if field in raw
    }
    return PedagogySettings(**values)

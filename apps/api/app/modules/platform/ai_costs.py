"""AI usage, cost estimate and monthly budgets (AI_ARCHITECTURE §14, DEC-072).

Every provider call writes one `ai_usage` row with an estimated cost from a price table
(defaults below, overridable in `platform_settings.ai_pricing`). Spending is also counted per
month in Redis, for the budget checks made during learners' requests (they cannot read
`ai_usage`, which is platform-only):
- platform budget `ai_monthly_budget_micros` (0 = no limit) covers everything; reached → every
  AI feature is unavailable until the next month;
- a school budget `schools.settings.ai_monthly_budget_micros` covers the AI used in that
  school's context (teachers' drafts, corrections and AI practice in its courses); a learner's
  own Parcours 2 conversations are charged to the platform only.
Costs are in micro-dollars (1 USD = 1 000 000).
"""

import uuid
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.core.db import get_accounting_session_factory
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.redis import get_redis
from app.core.rls import set_rls_context
from app.integrations.llm.gateway import CallRecord
from app.modules.platform.models import AIUsage, AIUsageFeature, AIUsageStatus
from app.modules.platform.settings_store import load_raw_settings

log = structlog.get_logger()

# USD per million tokens (input, output): list prices used as an estimate, free tiers included.
DEFAULT_PRICING: dict[str, tuple[float, float]] = {
    "mock-1": (0.0, 0.0),
    "gemini-3.5-flash-lite": (0.10, 0.40),
    "gemini-3.6-flash": (0.30, 2.50),
}
FALLBACK_PRICE = (0.50, 2.00)  # unknown model: a cautious estimate
ALERT_RATIO = 0.8
_ALGIERS = ZoneInfo("Africa/Algiers")


def _month(now: datetime) -> str:
    return now.strftime("%Y%m")


def _key(scope: str, now: datetime) -> str:
    return f"ai_spend:{_month(now)}:{scope}"


def price_of(model: str, raw: dict[str, Any]) -> tuple[float, float]:
    custom = raw.get("ai_pricing")
    if isinstance(custom, dict) and isinstance(custom.get(model), list | tuple):
        values = custom[model]
        if len(values) == 2:
            return float(values[0]), float(values[1])
    return DEFAULT_PRICING.get(model, FALLBACK_PRICE)


def estimate_micros(model: str, input_tokens: int, output_tokens: int, raw: dict[str, Any]) -> int:
    price_in, price_out = price_of(model, raw)
    return round(input_tokens * price_in + output_tokens * price_out)  # tokens x $/M = micro-$


async def record(
    session: AsyncSession,
    *,
    user_id: uuid.UUID | None,
    school_id: uuid.UUID | None,
    feature: AIUsageFeature,
    calls: list[CallRecord],
) -> int:
    """One `ai_usage` row per call; returns the total estimated cost."""
    if not calls:
        return 0
    raw = await load_raw_settings(session)
    now = utcnow()
    total = 0
    for call in calls:
        cost = estimate_micros(call.model, call.input_tokens, call.output_tokens, raw)
        total += cost
        session.add(
            AIUsage(
                id=uuid7(),
                user_id=user_id,
                school_id=school_id,
                feature=feature,
                provider=call.provider,
                model=call.model,
                input_tokens=call.input_tokens,
                output_tokens=call.output_tokens,
                latency_ms=call.latency_ms,
                estimated_cost_micros=cost,
                status=AIUsageStatus(call.status),
                created_at=now,
            )
        )
    if total:
        redis = get_redis()
        pipe = redis.pipeline(transaction=True)
        for scope in ("platform", f"school:{school_id}" if school_id else None):
            if scope:
                pipe.incrby(_key(scope, now), total)
                pipe.expire(_key(scope, now), 40 * 86400)
        await pipe.execute()
    return total


async def month_spend(scope: str) -> int:
    value = await get_redis().get(_key(scope, utcnow()))
    return int(value or 0)


def school_budget(settings: dict[str, Any] | None) -> int:
    value = (settings or {}).get("ai_monthly_budget_micros")
    return int(value) if isinstance(value, int | float) and value > 0 else 0


async def ensure_available(
    session: AsyncSession,
    *,
    school_id: uuid.UUID | None,
    school_settings: dict[str, Any] | None = None,
) -> None:
    """503 when AI is switched off or a monthly budget is used up (never a dead button: the
    UI shows the reason)."""
    raw = await load_raw_settings(session)
    if raw.get("ai_enabled", True) is False:
        raise AppError(503, "ai_disabled", "L'IA est désactivée par la plateforme.")
    platform_budget = raw.get("ai_monthly_budget_micros") or 0
    if platform_budget and await month_spend("platform") >= int(platform_budget):
        raise AppError(
            503,
            "ai_budget_exhausted",
            "Le budget IA du mois est atteint : les fonctions IA reviennent le mois prochain.",
        )
    if school_id is not None:
        if school_settings is None:
            from app.modules.schools.models import School

            school = await session.get(School, school_id)
            school_settings = school.settings if school is not None else None
        budget = school_budget(school_settings)
        if budget and await month_spend(f"school:{school_id}") >= budget:
            raise AppError(
                503,
                "ai_budget_exhausted",
                "Le budget IA de votre établissement est atteint pour ce mois.",
            )


# --- learner daily quota (AI_ARCHITECTURE §14) -------------------------------------------------
# One bucket per learner shared by every AI feature they trigger themselves (conversation
# turns, free-text corrections): `ai_daily_messages_per_user` per rolling day.

QUOTA_WINDOW_SECONDS = 86400


def _quota_key(user_id: uuid.UUID) -> str:
    from app.core.rate_limit import hash_identifier

    return f"rl:ai_learner_daily:{hash_identifier(str(user_id))}"


async def learner_quota(user_id: uuid.UUID, limit: int) -> tuple[int, datetime | None]:
    """(messages used, reset time) without consuming anything."""
    redis = get_redis()
    key = _quota_key(user_id)
    used = int(await redis.get(key) or 0)
    ttl = await redis.ttl(key) if used else -1
    resets = utcnow() + timedelta(seconds=ttl) if ttl and ttl > 0 else None
    return min(used, limit), resets


async def consume_learner_quota(user_id: uuid.UUID, limit: int) -> None:
    """Count one AI message; 429 `quota_exceeded` with the reset time past the limit."""
    redis = get_redis()
    key = _quota_key(user_id)
    pipe = redis.pipeline(transaction=True)
    pipe.set(key, 0, ex=QUOTA_WINDOW_SECONDS, nx=True)
    pipe.incr(key)
    _, count = await pipe.execute()
    if count > limit:
        await redis.decr(key)  # a refused request does not count
        ttl = max(int(await redis.ttl(key)), 1)
        resets = utcnow() + timedelta(seconds=ttl)
        raise AppError(
            429,
            "quota_exceeded",
            "Tu as utilisé tous tes messages IA pour aujourd'hui. Ils reviennent le "
            f"{resets.astimezone(_ALGIERS):%d/%m à %H:%M}. Les révisions et les cours restent "
            "accessibles.",
            headers={"Retry-After": str(ttl)},
        )


def billed(calls: list[CallRecord]) -> bool:
    """True when the provider produced (and so billed) output in at least one call."""
    return any(c.output_tokens > 0 for c in calls)


async def record_detached(
    *, user_id: uuid.UUID | None, feature: AIUsageFeature, calls: list[CallRecord]
) -> None:
    """`record` in its own transaction: the cost of a call stays recorded even when the
    request that made it fails or rolls back afterwards."""
    if not calls:
        return
    try:
        async with get_accounting_session_factory()() as session, session.begin():
            # Least privilege: the learner's own context (policy `own_insert` on ai_usage).
            if user_id is not None:
                await set_rls_context(session, role="student", user_id=user_id)
            else:
                await set_rls_context(session, role="system")
            await record(session, user_id=user_id, school_id=None, feature=feature, calls=calls)
    except (SQLAlchemyError, OSError, TimeoutError):
        # The answer the learner paid for is not lost because bookkeeping failed: the miss is
        # logged with the figures needed to reconcile the budget by hand.
        log.error(
            "ai_cost_not_recorded",
            user_id=str(user_id) if user_id else None,
            feature=feature.value,
            calls=len(calls),
            exc_info=True,
        )


async def refund_learner_quota(user_id: uuid.UUID) -> None:
    """A failed AI call does not use up the learner's quota."""
    redis = get_redis()
    key = _quota_key(user_id)
    if int(await redis.get(key) or 0) > 0:
        await redis.decr(key)

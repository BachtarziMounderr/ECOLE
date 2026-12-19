"""Super-admin control of AI (AI_ARCHITECTURE §14, DEC-072): global switch, monthly budgets,
usage dashboard (per day, feature and school, estimated cost). No content is ever shown."""

import uuid
from datetime import date, datetime, timedelta

from pydantic import BaseModel, Field, model_validator
from sqlalchemy import Date, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.authz import Principal
from app.core.clock import utcnow
from app.core.errors import not_found
from app.modules.identity.schemas import StrictModel
from app.modules.platform import ai_costs
from app.modules.platform.models import AIUsage, AIUsageStatus, PlatformSetting
from app.modules.platform.settings_store import load_raw_settings
from app.modules.schools.models import School

MICROS = 1_000_000


def _usd(micros: int | float | None) -> float:
    return round((micros or 0) / MICROS, 4)


class AISettingsOut(BaseModel):
    ai_enabled: bool
    monthly_budget_usd: float  # 0 = no limit
    month_spend_usd: float
    alert: bool  # 80 % of the budget reached


class AISettingsPatch(StrictModel):
    ai_enabled: bool | None = None
    monthly_budget_usd: float | None = Field(default=None, ge=0, le=1_000_000)

    @model_validator(mode="after")
    def _not_empty(self) -> "AISettingsPatch":
        if not self.model_fields_set:
            raise ValueError("no_change")
        return self


class SchoolBudgetPatch(StrictModel):
    monthly_budget_usd: float = Field(ge=0, le=1_000_000)  # 0 = no school limit


class DayUsage(BaseModel):
    date: date
    calls: int
    errors: int
    cost_usd: float


class FeatureUsage(BaseModel):
    feature: str
    calls: int
    errors: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    avg_latency_ms: int


class SchoolUsage(BaseModel):
    school_id: uuid.UUID | None  # None = platform (autonomous learners, Parcours 2)
    school_name: str | None
    calls: int
    cost_usd: float
    month_spend_usd: float
    monthly_budget_usd: float


class UsageOut(BaseModel):
    since: date
    total_calls: int
    total_errors: int
    total_cost_usd: float
    days: list[DayUsage]
    features: list[FeatureUsage]
    schools: list[SchoolUsage]


async def ai_settings(session: AsyncSession) -> AISettingsOut:
    raw = await load_raw_settings(session)
    budget = int(raw.get("ai_monthly_budget_micros") or 0)
    spent = await ai_costs.month_spend("platform")
    return AISettingsOut(
        ai_enabled=raw.get("ai_enabled", True) is not False,
        monthly_budget_usd=_usd(budget),
        month_spend_usd=_usd(spent),
        alert=bool(budget) and spent >= budget * ai_costs.ALERT_RATIO,
    )


async def _set(session: AsyncSession, key: str, value: object, actor: Principal) -> None:
    row = await session.get(PlatformSetting, key)
    if row is None:
        session.add(PlatformSetting(key=key, value=value, updated_by=actor.user_id))
    else:
        row.value = value
        row.updated_by = actor.user_id
        row.updated_at = utcnow()


async def update_ai_settings(
    session: AsyncSession, actor: Principal, body: AISettingsPatch
) -> AISettingsOut:
    before = await ai_settings(session)
    changes: dict[str, object] = {}
    if body.ai_enabled is not None:
        await _set(session, "ai_enabled", body.ai_enabled, actor)
        changes["ai_enabled"] = {"from": before.ai_enabled, "to": body.ai_enabled}
    if body.monthly_budget_usd is not None:
        micros = round(body.monthly_budget_usd * MICROS)
        await _set(session, "ai_monthly_budget_micros", micros, actor)
        changes["monthly_budget_usd"] = {
            "from": before.monthly_budget_usd,
            "to": body.monthly_budget_usd,
        }
    await audit(
        session,
        "platform.ai_settings_updated",
        actor_id=actor.user_id,
        actor_role=actor.role.value,
        metadata=changes,
    )
    await session.flush()
    return await ai_settings(session)


async def set_school_budget(
    session: AsyncSession, actor: Principal, school_id: uuid.UUID, body: SchoolBudgetPatch
) -> SchoolUsage:
    school = await session.get(School, school_id)
    if school is None:
        raise not_found()
    settings = dict(school.settings or {})
    before = _usd(ai_costs.school_budget(settings))
    micros = round(body.monthly_budget_usd * MICROS)
    if micros:
        settings["ai_monthly_budget_micros"] = micros
    else:
        settings.pop("ai_monthly_budget_micros", None)
    school.settings = settings
    await audit(
        session,
        "platform.school_ai_budget_updated",
        actor_id=actor.user_id,
        actor_role=actor.role.value,
        school_id=school.id,
        target_type="school",
        target_id=school.id,
        metadata={"from": before, "to": body.monthly_budget_usd},
    )
    await session.flush()
    return SchoolUsage(
        school_id=school.id,
        school_name=school.name,
        calls=0,
        cost_usd=0,
        month_spend_usd=_usd(await ai_costs.month_spend(f"school:{school.id}")),
        monthly_budget_usd=body.monthly_budget_usd,
    )


async def usage(session: AsyncSession, days: int) -> UsageOut:
    since_dt: datetime = utcnow() - timedelta(days=days)
    errors = func.count().filter(AIUsage.status != AIUsageStatus.OK)
    cost = func.coalesce(func.sum(AIUsage.estimated_cost_micros), 0)
    day = cast(func.timezone("Africa/Algiers", AIUsage.created_at), Date)
    day_rows = await session.execute(
        select(day, func.count(), errors, cost)
        .where(AIUsage.created_at >= since_dt)
        .group_by(day)
        .order_by(day)
    )
    feature_rows = await session.execute(
        select(
            AIUsage.feature,
            func.count(),
            errors,
            func.coalesce(func.sum(AIUsage.input_tokens), 0),
            func.coalesce(func.sum(AIUsage.output_tokens), 0),
            cost,
            func.coalesce(func.avg(AIUsage.latency_ms), 0),
        )
        .where(AIUsage.created_at >= since_dt)
        .group_by(AIUsage.feature)
        .order_by(cost.desc())
    )
    school_rows = await session.execute(
        select(AIUsage.school_id, School.name, School.settings, func.count(), cost)
        .outerjoin(School, School.id == AIUsage.school_id)
        .where(AIUsage.created_at >= since_dt)
        .group_by(AIUsage.school_id, School.name, School.settings)
        .order_by(cost.desc())
    )
    days_out = [
        DayUsage(date=d, calls=c, errors=e, cost_usd=_usd(m)) for d, c, e, m in day_rows.all()
    ]
    features = [
        FeatureUsage(
            feature=f.value,
            calls=c,
            errors=e,
            input_tokens=int(i),
            output_tokens=int(o),
            cost_usd=_usd(m),
            avg_latency_ms=int(lat),
        )
        for f, c, e, i, o, m, lat in feature_rows.all()
    ]
    schools = []
    for school_id, name, settings, calls, micros in school_rows.all():
        scope = f"school:{school_id}" if school_id else "platform"
        schools.append(
            SchoolUsage(
                school_id=school_id,
                school_name=name,
                calls=calls,
                cost_usd=_usd(micros),
                month_spend_usd=_usd(await ai_costs.month_spend(scope)) if school_id else 0,
                monthly_budget_usd=_usd(ai_costs.school_budget(settings)),
            )
        )
    return UsageOut(
        since=since_dt.date(),
        total_calls=sum(d.calls for d in days_out),
        total_errors=sum(d.errors for d in days_out),
        total_cost_usd=round(sum(d.cost_usd for d in days_out), 4),
        days=days_out,
        features=features,
        schools=schools,
    )

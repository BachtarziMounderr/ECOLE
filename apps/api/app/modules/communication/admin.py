"""Super-admin management of the global situation library (spec §15, Phase 10)."""

import uuid

from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.authz import Principal
from app.core.errors import AppError, not_found
from app.core.ids import uuid7
from app.domain.bridge import CEFR_ORDER
from app.modules.communication.models import Conversation, Situation, SituationCategory
from app.modules.content.models import ContentScope
from app.modules.identity.schemas import StrictModel

Level = str


class SituationAdminOut(BaseModel):
    id: uuid.UUID
    slug: str
    category: SituationCategory
    title_fr: str
    objective_fr: str
    scenario: str
    min_level: str
    max_level: str
    keywords: list[str]
    is_active: bool
    conversations: int


def _keywords(value: list[str] | None) -> list[str] | None:
    if value is None:
        return None
    out: list[str] = []
    for k in value:
        k = " ".join(k.split())
        if k and k.casefold() not in {o.casefold() for o in out}:
            out.append(k[:60])
    return out[:30]


def _check_levels(low: str | None, high: str | None) -> None:
    for value in (low, high):
        if value is not None and value not in CEFR_ORDER:
            raise ValueError("unknown_level")
    if low and high and CEFR_ORDER.index(low) > CEFR_ORDER.index(high):
        raise ValueError("min_level_above_max_level")


class SituationIn(StrictModel):
    slug: str = Field(min_length=3, max_length=80, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    category: SituationCategory
    title_fr: str = Field(min_length=2, max_length=120)
    objective_fr: str = Field(min_length=5, max_length=300)
    scenario: str = Field(min_length=20, max_length=2000)
    min_level: Level
    max_level: Level
    keywords: list[str] = Field(default_factory=list, max_length=30)
    is_active: bool = True

    _kw = field_validator("keywords")(_keywords)

    @model_validator(mode="after")
    def _levels(self) -> "SituationIn":
        _check_levels(self.min_level, self.max_level)
        return self


class SituationPatch(StrictModel):
    category: SituationCategory | None = None
    title_fr: str | None = Field(default=None, min_length=2, max_length=120)
    objective_fr: str | None = Field(default=None, min_length=5, max_length=300)
    scenario: str | None = Field(default=None, min_length=20, max_length=2000)
    min_level: Level | None = None
    max_level: Level | None = None
    keywords: list[str] | None = Field(default=None, max_length=30)
    is_active: bool | None = None

    _kw = field_validator("keywords")(_keywords)

    @model_validator(mode="after")
    def _levels(self) -> "SituationPatch":
        if not self.model_fields_set:
            raise ValueError("no_change")
        _check_levels(self.min_level, self.max_level)
        return self


async def _out(session: AsyncSession, s: Situation) -> SituationAdminOut:
    count = await session.scalar(
        select(func.count()).select_from(Conversation).where(Conversation.situation_id == s.id)
    )
    return SituationAdminOut(
        id=s.id,
        slug=s.slug,
        category=s.category,
        title_fr=s.title_fr,
        objective_fr=s.objective_fr,
        scenario=s.scenario,
        min_level=s.min_level,
        max_level=s.max_level,
        keywords=list(s.keywords or []),
        is_active=s.is_active,
        conversations=count or 0,
    )


async def list_situations(session: AsyncSession) -> list[SituationAdminOut]:
    rows = (
        await session.scalars(
            select(Situation)
            .where(Situation.school_id.is_(None))
            .order_by(Situation.category, Situation.slug)
        )
    ).all()
    return [await _out(session, s) for s in rows]


async def create_situation(
    session: AsyncSession, actor: Principal, body: SituationIn
) -> SituationAdminOut:
    if await session.scalar(select(Situation.id).where(Situation.slug == body.slug)):
        raise AppError(409, "slug_taken", "Cet identifiant de situation existe déjà.")
    situation = Situation(
        id=uuid7(),
        scope=ContentScope.GLOBAL,
        school_id=None,
        **body.model_dump(),
    )
    session.add(situation)
    await session.flush()
    await audit(
        session,
        "platform.situation_created",
        actor_id=actor.user_id,
        actor_role=actor.role.value,
        target_type="situation",
        target_id=situation.id,
        metadata={"slug": situation.slug},
    )
    return await _out(session, situation)


async def update_situation(
    session: AsyncSession, actor: Principal, situation_id: uuid.UUID, body: SituationPatch
) -> SituationAdminOut:
    situation = await session.get(Situation, situation_id)
    if situation is None or situation.school_id is not None:
        raise not_found()
    changes = body.model_dump(exclude_unset=True)
    # An explicit null means "unchanged" (nulls are never written below).
    low = changes.get("min_level") or situation.min_level
    high = changes.get("max_level") or situation.max_level
    if CEFR_ORDER.index(low) > CEFR_ORDER.index(high):
        raise AppError(
            422, "validation_error", "Le niveau minimum doit précéder le niveau maximum."
        )
    for key, value in changes.items():
        if value is not None:
            setattr(situation, key, value)
    await audit(
        session,
        "platform.situation_updated",
        actor_id=actor.user_id,
        actor_role=actor.role.value,
        target_type="situation",
        target_id=situation.id,
        metadata={"fields": sorted(changes)},
    )
    await session.flush()
    return await _out(session, situation)

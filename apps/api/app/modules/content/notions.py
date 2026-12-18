"""Notions: the units the SRS schedules (§13, REQ-CNT-018). Authors create global (super-admin)
or school notions; a learner's personal notions (Phase 9) never appear here."""

import re
import unicodedata
import uuid

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import Principal
from app.core.errors import forbidden
from app.core.ids import uuid7
from app.core.pagination import Page, decode_cursor, page_of
from app.modules.content.courses import language_available
from app.modules.content.models import ContentScope, Notion, NotionKind
from app.modules.content.schemas import NotionCreate, NotionOut
from app.modules.identity.models import UserRole
from app.modules.school import scope as school_scope

_SPACES = re.compile(r"\s+")


def normalized_key(front: str) -> str:
    """Deduplication key: case, accents-compatible forms, spacing and final punctuation."""
    text = unicodedata.normalize("NFKC", front).translate({0x2019: "'", 0x2018: "'"})
    return _SPACES.sub(" ", text).strip().strip(".!?;:").strip().casefold()[:120]


def _out(notion: Notion) -> NotionOut:
    return NotionOut(
        id=notion.id,
        language_code=notion.language_code,
        kind=notion.kind,
        scope=notion.scope,
        front=notion.front,
        back=notion.back,
        explanation=notion.explanation,
        examples=list(notion.examples),
        cefr_level=notion.cefr_level,
        base_difficulty=notion.base_difficulty,
    )


def _visible(principal: Principal) -> object:
    if principal.role == UserRole.SUPER_ADMIN:
        return Notion.school_id.is_(None)
    return or_(Notion.school_id.is_(None), Notion.school_id == school_scope.school_id_of(principal))


async def list_notions(
    session: AsyncSession,
    principal: Principal,
    *,
    language: str | None,
    q: str | None,
    limit: int,
    cursor: str | None,
) -> Page[NotionOut]:
    stmt = (
        select(Notion)
        .where(_visible(principal), Notion.owner_id.is_(None))  # type: ignore[arg-type]
        .order_by(Notion.id.desc())
        .limit(limit + 1)
    )
    after = decode_cursor(cursor)
    if after is not None:
        stmt = stmt.where(Notion.id < after)
    if language:
        stmt = stmt.where(Notion.language_code == language)
    if q and (key := normalized_key(q)):
        stmt = stmt.where(
            or_(Notion.normalized_key.contains(key, autoescape=True), Notion.back.ilike(f"%{q}%"))
        )
    rows = list((await session.execute(stmt)).scalars().all())
    return page_of(
        [_out(n) for n in rows[:limit]], limit, rows[limit - 1].id if len(rows) > limit else None
    )


async def create_notion(
    session: AsyncSession, principal: Principal, body: NotionCreate
) -> tuple[NotionOut, bool]:
    """Returns (notion, created). An existing notion with the same key is returned as is."""
    if principal.role == UserRole.SUPER_ADMIN:
        school_id = None
    elif principal.is_staff:
        school_id = school_scope.school_id_of(principal)
    else:
        raise forbidden()
    await language_available(session, principal, body.language_code, global_scope=school_id is None)
    notion, created = await find_or_create(
        session,
        school_id=school_id,
        language_code=body.language_code,
        kind=body.kind,
        front=body.front,
        back=body.back,
        explanation=body.explanation,
        examples=list(body.examples),
        cefr_level=body.cefr_level,
        base_difficulty=body.base_difficulty,
        created_by=principal.user_id,
    )
    return _out(notion), created


async def find_or_create(
    session: AsyncSession,
    *,
    school_id: uuid.UUID | None,
    language_code: str,
    kind: NotionKind,
    front: str,
    back: str,
    explanation: str | None,
    examples: list[str],
    cefr_level: str | None,
    base_difficulty: int,
    created_by: uuid.UUID | None,
) -> tuple[Notion, bool]:
    """Global (school_id None) or school notion; the existing one wins on the same key."""
    scope = ContentScope.GLOBAL if school_id is None else ContentScope.SCHOOL
    key = normalized_key(front)
    existing = await session.scalar(
        select(Notion).where(
            Notion.language_code == language_code,
            Notion.scope == scope,
            Notion.school_id.is_(None) if school_id is None else Notion.school_id == school_id,
            Notion.owner_id.is_(None),
            Notion.normalized_key == key,
        )
    )
    if existing is not None:
        return existing, False
    notion = Notion(
        id=uuid7(),
        language_code=language_code,
        kind=kind,
        normalized_key=key,
        scope=scope,
        school_id=school_id,
        front=front,
        back=back,
        explanation=explanation,
        examples=examples,
        cefr_level=cefr_level,
        base_difficulty=base_difficulty,
        created_by=created_by,
    )
    session.add(notion)
    await session.flush()
    return notion, True

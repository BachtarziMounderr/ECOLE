"""Super-admin supervision: reference data, pedagogy settings, dashboard, audit (§35, §41)."""

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.authz import Principal
from app.core.clock import utcnow
from app.core.errors import AppError, not_found
from app.core.pagination import Page, decode_cursor, page_of
from app.modules.identity.models import User, UserRole, UserStatus
from app.modules.organization.models import MembershipStatus, SchoolMembership
from app.modules.platform.models import AuditLog, CefrLevel, Language, PlatformSetting
from app.modules.platform.schemas import (
    AuditLogOut,
    DashboardOut,
    LanguageIn,
    LanguagePatch,
    LevelPatch,
    SettingsOut,
    SettingsPatch,
)
from app.modules.platform.settings_store import load_pedagogy_settings
from app.modules.schools.models import School, SchoolStatus

# --- languages & levels ----------------------------------------------------------------------


async def list_languages(session: AsyncSession) -> list[Language]:
    return list((await session.execute(select(Language).order_by(Language.code))).scalars())


async def create_language(session: AsyncSession, actor: Principal, data: LanguageIn) -> Language:
    if await session.get(Language, data.code) is not None:
        raise AppError(409, "already_exists", "Cette langue existe déjà.")
    # A new language starts inactive: content and voices must exist before learners see it.
    language = Language(**data.model_dump(), is_active=False)
    session.add(language)
    await audit(
        session,
        "platform.language_created",
        actor_id=actor.user_id,
        actor_role=actor.role.value,
        metadata={"code": data.code},
    )
    return language


async def update_language(
    session: AsyncSession, actor: Principal, code: str, data: LanguagePatch
) -> Language:
    language = await session.get(Language, code)
    if language is None:
        raise not_found()
    changes = data.model_dump(exclude_unset=True)
    for key, value in changes.items():
        if value is None and key != "tts_voice_default":
            continue
        setattr(language, key, value)
    # Deactivating hides the language from new choices; no data is deleted (REQ-SA-005).
    await audit(
        session,
        "platform.language_updated",
        actor_id=actor.user_id,
        actor_role=actor.role.value,
        metadata={"code": code, "fields": sorted(changes)},
    )
    return language


async def list_levels(session: AsyncSession) -> list[CefrLevel]:
    return list((await session.execute(select(CefrLevel).order_by(CefrLevel.rank))).scalars())


async def update_level(
    session: AsyncSession, actor: Principal, code: str, data: LevelPatch
) -> CefrLevel:
    level = await session.get(CefrLevel, code)
    if level is None:
        raise not_found()
    changes = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
    for key, value in changes.items():
        setattr(level, key, value)
    await audit(
        session,
        "platform.level_updated",
        actor_id=actor.user_id,
        actor_role=actor.role.value,
        metadata={"code": code, "fields": sorted(changes)},
    )
    return level


# --- pedagogy settings ------------------------------------------------------------------------


async def get_settings_out(session: AsyncSession) -> SettingsOut:
    current = await load_pedagogy_settings(session)
    return SettingsOut(**current.__dict__)


async def update_settings(
    session: AsyncSession, actor: Principal, data: SettingsPatch
) -> SettingsOut:
    current = (await get_settings_out(session)).model_dump()
    changes = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None}
    merged = {**current, **changes}
    if not (
        merged["level_down_threshold"]
        < merged["lesson_pass_threshold"]
        <= merged["level_up_threshold"]
    ):
        raise AppError(
            422,
            "validation_error",
            "Les seuils doivent respecter : baisse de niveau < validation d'une leçon "
            "≤ montée de niveau.",
            errors=[{"field": "thresholds", "code": "incoherent_thresholds", "message": ""}],
        )
    if not merged["placement_down_threshold"] < merged["placement_up_threshold"]:
        raise AppError(
            422,
            "validation_error",
            "Test de niveau : le seuil de descente doit être inférieur au seuil de montée.",
            errors=[{"field": "placement", "code": "incoherent_thresholds", "message": ""}],
        )
    now = utcnow()
    for key, value in changes.items():
        row = await session.get(PlatformSetting, key)
        if row is None:
            session.add(PlatformSetting(key=key, value=value, updated_by=actor.user_id))
        else:
            row.value = value
            row.updated_by = actor.user_id
            row.updated_at = now
    await audit(
        session,
        "platform.settings_updated",
        actor_id=actor.user_id,
        actor_role=actor.role.value,
        metadata={k: {"from": current[k], "to": v} for k, v in changes.items()},
    )
    return SettingsOut(**merged)


# --- dashboard & audit ------------------------------------------------------------------------


async def dashboard(session: AsyncSession) -> DashboardOut:
    now = utcnow()
    schools = dict(
        (await session.execute(select(School.status, func.count()).group_by(School.status))).all()
    )
    roles = dict(
        (
            await session.execute(
                select(User.role, func.count())
                .where(User.status != UserStatus.DELETED)
                .group_by(User.role)
            )
        ).all()
    )
    in_schools = select(SchoolMembership.user_id).where(
        SchoolMembership.status == MembershipStatus.ACTIVE
    )
    students_in_schools = await session.scalar(
        select(func.count(func.distinct(SchoolMembership.user_id))).where(
            SchoolMembership.status == MembershipStatus.ACTIVE
        )
    )
    autonomous = await session.scalar(
        select(func.count())
        .select_from(User)
        .where(
            User.role == UserRole.STUDENT,
            User.status != UserStatus.DELETED,
            User.id.not_in(in_schools),
        )
    )
    active_30d = await session.scalar(
        select(func.count())
        .select_from(User)
        .where(User.role == UserRole.STUDENT, User.last_login_at >= now - timedelta(days=30))
    )
    signups_7d = await session.scalar(
        select(func.count())
        .select_from(User)
        .where(User.role == UserRole.STUDENT, User.created_at >= now - timedelta(days=7))
    )
    return DashboardOut(
        schools_active=schools.get(SchoolStatus.ACTIVE, 0),
        schools_suspended=schools.get(SchoolStatus.SUSPENDED, 0),
        schools_archived=schools.get(SchoolStatus.ARCHIVED, 0),
        school_admins=roles.get(UserRole.SCHOOL_ADMIN, 0),
        teachers=roles.get(UserRole.TEACHER, 0),
        students_in_schools=students_in_schools or 0,
        autonomous_learners=autonomous or 0,
        students_active_30d=active_30d or 0,
        signups_7d=signups_7d or 0,
    )


async def audit_logs(
    session: AsyncSession,
    *,
    limit: int,
    cursor: str | None,
    school_id: uuid.UUID | None = None,
    action: str | None = None,
    actor_id: uuid.UUID | None = None,
) -> Page[AuditLogOut]:
    stmt = (
        select(AuditLog, User.email, School.name)
        .outerjoin(User, User.id == AuditLog.actor_id)
        .outerjoin(School, School.id == AuditLog.school_id)
        .order_by(AuditLog.id.desc())
        .limit(limit + 1)
    )
    after = decode_cursor(cursor)
    if after is not None:
        stmt = stmt.where(AuditLog.id < after)
    if school_id is not None:
        stmt = stmt.where(AuditLog.school_id == school_id)
    if action:
        stmt = stmt.where(AuditLog.action.startswith(action, autoescape=True))
    if actor_id is not None:
        stmt = stmt.where(AuditLog.actor_id == actor_id)
    rows = (await session.execute(stmt)).all()
    items = [
        AuditLogOut(
            id=log.id,
            created_at=log.created_at,
            action=log.action,
            actor_id=log.actor_id,
            actor_email=email,
            actor_role=log.actor_role,
            school_id=log.school_id,
            school_name=school_name,
            target_type=log.target_type,
            target_id=log.target_id,
            metadata=_safe_metadata(log.metadata_),
        )
        for log, email, school_name in rows
    ]
    last = items[limit - 1].id if len(items) > limit else None
    return page_of(items, limit, last)


def _safe_metadata(meta: dict[str, Any]) -> dict[str, Any]:
    """Defense in depth: never echo anything that looks like a secret."""
    return {
        k: v for k, v in meta.items() if not any(s in k for s in ("password", "token", "secret"))
    }

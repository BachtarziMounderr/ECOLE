"""Super-admin API (`/api/v1/platform`): every route requires role super_admin + MFA."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.core.authz import DbSession, SuperAdmin
from app.core.pagination import Cursor, Limit, Page
from app.modules.communication import admin as situations
from app.modules.platform import ai_admin, service
from app.modules.platform.schemas import (
    AuditLogOut,
    DashboardOut,
    LanguageIn,
    LanguageOut,
    LanguagePatch,
    LevelOut,
    LevelPatch,
    SettingsOut,
    SettingsPatch,
)
from app.modules.schools import service as schools
from app.modules.schools.schemas import (
    AdminCreate,
    AdminPatch,
    SchoolCreate,
    SchoolDetail,
    SchoolPatch,
    SchoolStatusLiteral,
    SchoolSummary,
    UserSummary,
)

platform_router = APIRouter(prefix="/platform", tags=["platform"])


@platform_router.get("/dashboard", response_model=DashboardOut)
async def dashboard(_: SuperAdmin, session: DbSession) -> DashboardOut:
    return await service.dashboard(session)


# --- languages & levels ----------------------------------------------------------------------


@platform_router.get("/languages", response_model=list[LanguageOut])
async def list_languages(_: SuperAdmin, session: DbSession) -> list[LanguageOut]:
    return [LanguageOut.model_validate(x) for x in await service.list_languages(session)]


@platform_router.post("/languages", response_model=LanguageOut, status_code=status.HTTP_201_CREATED)
async def create_language(body: LanguageIn, actor: SuperAdmin, session: DbSession) -> LanguageOut:
    return LanguageOut.model_validate(await service.create_language(session, actor, body))


@platform_router.patch("/languages/{code}", response_model=LanguageOut)
async def update_language(
    code: str, body: LanguagePatch, actor: SuperAdmin, session: DbSession
) -> LanguageOut:
    return LanguageOut.model_validate(await service.update_language(session, actor, code, body))


@platform_router.get("/levels", response_model=list[LevelOut])
async def list_levels(_: SuperAdmin, session: DbSession) -> list[LevelOut]:
    return [LevelOut.model_validate(x) for x in await service.list_levels(session)]


@platform_router.patch("/levels/{code}", response_model=LevelOut)
async def update_level(
    code: str, body: LevelPatch, actor: SuperAdmin, session: DbSession
) -> LevelOut:
    return LevelOut.model_validate(await service.update_level(session, actor, code, body))


# --- settings & audit -------------------------------------------------------------------------


@platform_router.get("/settings", response_model=SettingsOut)
async def get_settings(_: SuperAdmin, session: DbSession) -> SettingsOut:
    return await service.get_settings_out(session)


@platform_router.patch("/settings", response_model=SettingsOut)
async def update_settings(
    body: SettingsPatch, actor: SuperAdmin, session: DbSession
) -> SettingsOut:
    return await service.update_settings(session, actor, body)


# --- AI: switch, budgets, usage (DEC-072) ---------------------------------------------------


@platform_router.get("/ai", response_model=ai_admin.AISettingsOut)
async def get_ai(_: SuperAdmin, session: DbSession) -> ai_admin.AISettingsOut:
    return await ai_admin.ai_settings(session)


@platform_router.patch("/ai", response_model=ai_admin.AISettingsOut)
async def update_ai(
    body: ai_admin.AISettingsPatch, actor: SuperAdmin, session: DbSession
) -> ai_admin.AISettingsOut:
    return await ai_admin.update_ai_settings(session, actor, body)


@platform_router.get("/ai/usage", response_model=ai_admin.UsageOut)
async def ai_usage(
    _: SuperAdmin, session: DbSession, days: Annotated[int, Query(ge=1, le=366)] = 30
) -> ai_admin.UsageOut:
    return await ai_admin.usage(session, days)


@platform_router.put("/schools/{school_id}/ai-budget", response_model=ai_admin.SchoolUsage)
async def school_ai_budget(
    school_id: uuid.UUID, body: ai_admin.SchoolBudgetPatch, actor: SuperAdmin, session: DbSession
) -> ai_admin.SchoolUsage:
    return await ai_admin.set_school_budget(session, actor, school_id, body)


# --- communication situations (§15) ----------------------------------------------------------


@platform_router.get("/situations", response_model=list[situations.SituationAdminOut])
async def list_situations(_: SuperAdmin, session: DbSession) -> list[situations.SituationAdminOut]:
    return await situations.list_situations(session)


@platform_router.post(
    "/situations", response_model=situations.SituationAdminOut, status_code=status.HTTP_201_CREATED
)
async def create_situation(
    body: situations.SituationIn, actor: SuperAdmin, session: DbSession
) -> situations.SituationAdminOut:
    return await situations.create_situation(session, actor, body)


@platform_router.patch("/situations/{situation_id}", response_model=situations.SituationAdminOut)
async def update_situation(
    situation_id: uuid.UUID, body: situations.SituationPatch, actor: SuperAdmin, session: DbSession
) -> situations.SituationAdminOut:
    return await situations.update_situation(session, actor, situation_id, body)


@platform_router.get("/audit-logs", response_model=Page[AuditLogOut])
async def audit_logs(
    _: SuperAdmin,
    session: DbSession,
    limit: Limit = 50,
    cursor: Cursor = None,
    school_id: uuid.UUID | None = None,
    action: Annotated[str | None, Query(max_length=80)] = None,
    actor_id: uuid.UUID | None = None,
) -> Page[AuditLogOut]:
    return await service.audit_logs(
        session, limit=limit, cursor=cursor, school_id=school_id, action=action, actor_id=actor_id
    )


# --- schools ----------------------------------------------------------------------------------


@platform_router.get("/schools", response_model=Page[SchoolSummary])
async def list_schools(
    _: SuperAdmin,
    session: DbSession,
    limit: Limit = 50,
    cursor: Cursor = None,
    status_filter: Annotated[SchoolStatusLiteral | None, Query(alias="status")] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> Page[SchoolSummary]:
    return await schools.list_schools(
        session, limit=limit, cursor=cursor, status=status_filter, q=q
    )


@platform_router.post("/schools", response_model=SchoolDetail, status_code=status.HTTP_201_CREATED)
async def create_school(body: SchoolCreate, actor: SuperAdmin, session: DbSession) -> SchoolDetail:
    school = await schools.create_school(session, actor, body)
    await session.flush()
    return await schools.school_detail(session, school.id)


@platform_router.get("/schools/{school_id}", response_model=SchoolDetail)
async def get_school(school_id: uuid.UUID, _: SuperAdmin, session: DbSession) -> SchoolDetail:
    return await schools.school_detail(session, school_id)


@platform_router.patch("/schools/{school_id}", response_model=SchoolDetail)
async def update_school(
    school_id: uuid.UUID, body: SchoolPatch, actor: SuperAdmin, session: DbSession
) -> SchoolDetail:
    await schools.update_school(session, actor, school_id, body)
    await session.flush()
    return await schools.school_detail(session, school_id)


@platform_router.get("/schools/{school_id}/admins", response_model=list[UserSummary])
async def list_admins(school_id: uuid.UUID, _: SuperAdmin, session: DbSession) -> list[UserSummary]:
    return await schools.list_admins(session, school_id)


@platform_router.post(
    "/schools/{school_id}/admins",
    response_model=UserSummary,
    status_code=status.HTTP_201_CREATED,
)
async def create_admin(
    school_id: uuid.UUID, body: AdminCreate, actor: SuperAdmin, session: DbSession
) -> UserSummary:
    return await schools.create_admin(session, actor, school_id, body)


@platform_router.patch("/schools/{school_id}/admins/{user_id}", response_model=UserSummary)
async def update_admin(
    school_id: uuid.UUID,
    user_id: uuid.UUID,
    body: AdminPatch,
    actor: SuperAdmin,
    session: DbSession,
) -> UserSummary:
    return await schools.set_admin_status(session, actor, school_id, user_id, body.status)


@platform_router.post(
    "/schools/{school_id}/admins/{user_id}/temporary-password",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def reissue_admin_password(
    school_id: uuid.UUID, user_id: uuid.UUID, actor: SuperAdmin, session: DbSession
) -> None:
    await schools.reissue_admin_password(session, actor, school_id, user_id)

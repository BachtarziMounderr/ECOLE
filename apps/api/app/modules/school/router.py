"""School space API (`/api/v1/school`, `/api/v1/teach`), joining with an invitation code
(`/api/v1/auth/join`, `/api/v1/me/join-class`) — API_SPEC §3.5 to §3.9."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, File, Path, Query, Request, Response, UploadFile, status

from app.core.authz import DbSession, SchoolAdmin, Staff, Student, Teacher
from app.core.jobs import enqueue
from app.core.pagination import Cursor, Limit, Page
from app.core.rate_limit import hash_identifier, hit
from app.modules.organization.models import TeacherPermission
from app.modules.platform import service as platform_service
from app.modules.platform.schemas import AuditLogOut
from app.modules.school import (
    follow,
    imports,
    invitations,
    organization,
    scope,
    service,
    students,
)
from app.modules.school.schemas import (
    ClassCreate,
    ClassOut,
    ClassPatch,
    EnrollIn,
    GroupIn,
    ImportConfirmIn,
    ImportOut,
    ImportSummary,
    InvitationCreate,
    InvitationOut,
    InvitationPreview,
    InvitationRegenerate,
    InvitationUseOut,
    JoinCodeIn,
    JoinedOut,
    JoinIn,
    JoinPendingOut,
    LeaveIn,
    MembershipOut,
    MembersIn,
    PermissionsIn,
    PersonIn,
    SchoolDashboardOut,
    SchoolLanguagesIn,
    SchoolOut,
    SchoolSettingsIn,
    StudentCreate,
    StudentCreated,
    StudentInClass,
    StudentOut,
    StudentPatch,
    TeacherClassCreate,
    TeacherIdsIn,
    TeacherOut,
    TeacherPatch,
)

school_router = APIRouter(prefix="/school", tags=["school"])
teach_router = APIRouter(prefix="/teach", tags=["teach"])
join_router = APIRouter(tags=["join"])


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


# --- the school -------------------------------------------------------------------------------


@school_router.get("", response_model=SchoolOut)
async def get_school(principal: SchoolAdmin, session: DbSession) -> SchoolOut:
    return await service.get_school(session, principal)


@school_router.get("/dashboard", response_model=SchoolDashboardOut)
async def dashboard(principal: SchoolAdmin, session: DbSession) -> SchoolDashboardOut:
    return await service.dashboard(session, principal)


@school_router.patch("/settings", response_model=SchoolOut)
async def update_settings(
    body: SchoolSettingsIn, principal: SchoolAdmin, session: DbSession
) -> SchoolOut:
    return await service.update_settings(session, principal, body)


@school_router.put("/languages", response_model=SchoolOut)
async def set_languages(
    body: SchoolLanguagesIn, principal: SchoolAdmin, session: DbSession
) -> SchoolOut:
    return await service.set_languages(session, principal, body.languages)


@school_router.get("/audit-logs", response_model=Page[AuditLogOut])
async def audit_logs(
    principal: SchoolAdmin,
    session: DbSession,
    limit: Limit = 50,
    cursor: Cursor = None,
    action: Annotated[str | None, Query(max_length=80)] = None,
) -> Page[AuditLogOut]:
    return await platform_service.audit_logs(
        session, limit=limit, cursor=cursor, school_id=principal.school_id, action=action
    )


# --- teachers ---------------------------------------------------------------------------------


@school_router.get("/teachers", response_model=Page[TeacherOut])
async def list_teachers(
    principal: SchoolAdmin,
    session: DbSession,
    limit: Limit = 50,
    cursor: Cursor = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    status: Literal["pending_activation", "active", "suspended"] | None = None,
) -> Page[TeacherOut]:
    return await organization.list_teachers(
        session, principal, limit=limit, cursor=cursor, q=q, status=status
    )


@school_router.post("/teachers", response_model=TeacherOut, status_code=status.HTTP_201_CREATED)
async def create_teacher(body: PersonIn, principal: SchoolAdmin, session: DbSession) -> TeacherOut:
    return await organization.create_teacher(session, principal, body)


@school_router.patch("/teachers/{user_id}", response_model=TeacherOut)
async def update_teacher(
    user_id: uuid.UUID, body: TeacherPatch, principal: SchoolAdmin, session: DbSession
) -> TeacherOut:
    return await organization.update_teacher(session, principal, user_id, body)


@school_router.put("/teachers/{user_id}/permissions", response_model=TeacherOut)
async def set_permissions(
    user_id: uuid.UUID, body: PermissionsIn, principal: SchoolAdmin, session: DbSession
) -> TeacherOut:
    return await organization.set_permissions(session, principal, user_id, list(body.permissions))


@school_router.post("/teachers/{user_id}/temporary-password", status_code=status.HTTP_202_ACCEPTED)
async def reissue_teacher_password(
    user_id: uuid.UUID, principal: SchoolAdmin, session: DbSession
) -> None:
    await organization.reissue_teacher_password(session, principal, user_id)


# --- classes & groups -------------------------------------------------------------------------


@school_router.get("/classes", response_model=Page[ClassOut])
async def list_classes(
    principal: SchoolAdmin,
    session: DbSession,
    limit: Limit = 50,
    cursor: Cursor = None,
    language: Annotated[str | None, Query(max_length=8)] = None,
    level: Annotated[str | None, Query(max_length=2)] = None,
    status: Literal["active", "archived"] | None = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
) -> Page[ClassOut]:
    return await organization.list_classes(
        session,
        principal,
        limit=limit,
        cursor=cursor,
        language=language,
        level=level,
        status=status,
        q=q,
    )


@school_router.post("/classes", response_model=ClassOut, status_code=status.HTTP_201_CREATED)
async def create_class(body: ClassCreate, principal: SchoolAdmin, session: DbSession) -> ClassOut:
    return await organization.create_class(session, principal, body)


@school_router.get("/classes/{class_id}", response_model=ClassOut)
async def get_class(class_id: uuid.UUID, principal: Staff, session: DbSession) -> ClassOut:
    return await organization.class_out(
        session, await scope.class_in_scope(session, principal, class_id)
    )


@school_router.patch("/classes/{class_id}", response_model=ClassOut)
async def update_class(
    class_id: uuid.UUID, body: ClassPatch, principal: SchoolAdmin, session: DbSession
) -> ClassOut:
    return await organization.update_class(session, principal, class_id, body)


@school_router.put("/classes/{class_id}/teachers", response_model=ClassOut)
async def set_class_teachers(
    class_id: uuid.UUID, body: TeacherIdsIn, principal: SchoolAdmin, session: DbSession
) -> ClassOut:
    return await organization.set_class_teachers(session, principal, class_id, body.teacher_ids)


@school_router.get("/classes/{class_id}/students", response_model=list[StudentInClass])
async def class_students(
    class_id: uuid.UUID, principal: Staff, session: DbSession
) -> list[StudentInClass]:
    return await organization.class_students(session, principal, class_id)


@school_router.post("/classes/{class_id}/students", response_model=list[StudentInClass])
async def enroll_students(
    class_id: uuid.UUID, body: EnrollIn, principal: Staff, session: DbSession
) -> list[StudentInClass]:
    return await organization.enroll_members(
        session, principal, class_id, body.user_ids, body.group_id
    )


@school_router.delete(
    "/classes/{class_id}/students/{user_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def remove_student_from_class(
    class_id: uuid.UUID, user_id: uuid.UUID, principal: SchoolAdmin, session: DbSession
) -> None:
    await organization.remove_from_class(session, principal, class_id, user_id)


@school_router.post(
    "/classes/{class_id}/groups", response_model=ClassOut, status_code=status.HTTP_201_CREATED
)
async def create_group(
    class_id: uuid.UUID, body: GroupIn, principal: SchoolAdmin, session: DbSession
) -> ClassOut:
    return await organization.create_group(session, principal, class_id, body.name)


@school_router.patch("/groups/{group_id}", response_model=ClassOut)
async def rename_group(
    group_id: uuid.UUID, body: GroupIn, principal: SchoolAdmin, session: DbSession
) -> ClassOut:
    return await organization.rename_group(session, principal, group_id, body.name)


@school_router.delete("/groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_group(group_id: uuid.UUID, principal: SchoolAdmin, session: DbSession) -> None:
    await organization.delete_group(session, principal, group_id)


@school_router.put("/groups/{group_id}/members", response_model=ClassOut)
async def set_group_members(
    group_id: uuid.UUID, body: MembersIn, principal: SchoolAdmin, session: DbSession
) -> ClassOut:
    return await organization.set_group_members(session, principal, group_id, body.user_ids)


# --- students ---------------------------------------------------------------------------------


@school_router.get("/students", response_model=Page[StudentOut])
async def list_students(
    principal: Staff,
    session: DbSession,
    limit: Limit = 50,
    cursor: Cursor = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
    class_id: uuid.UUID | None = None,
    status: Literal["active", "left", "suspended"] | None = None,
) -> Page[StudentOut]:
    return await students.list_students(
        session, principal, limit=limit, cursor=cursor, q=q, class_id=class_id, status=status
    )


@school_router.post("/students", response_model=StudentCreated, status_code=status.HTTP_201_CREATED)
async def create_student(
    body: StudentCreate, principal: Staff, session: DbSession
) -> StudentCreated:
    # Each creation tells whether an e-mail already has an account: bound the pace (DEC-061).
    await hit("school_student_create", str(principal.user_id), limit=300, window_seconds=3600)
    await hit(
        "school_email_lookup",
        str(principal.user_id),
        limit=imports.EMAIL_LOOKUPS_PER_HOUR,
        window_seconds=3600,
    )
    return await students.create_student(session, principal, body)


@school_router.get("/students/{user_id}", response_model=StudentOut)
async def get_student(user_id: uuid.UUID, principal: Staff, session: DbSession) -> StudentOut:
    return await students.get_student(session, principal, user_id)


@school_router.patch("/students/{user_id}", response_model=StudentOut)
async def update_student(
    user_id: uuid.UUID, body: StudentPatch, principal: SchoolAdmin, session: DbSession
) -> StudentOut:
    return await students.update_student(session, principal, user_id, body)


@school_router.post("/students/{user_id}/resend-welcome", status_code=status.HTTP_202_ACCEPTED)
async def resend_welcome(user_id: uuid.UUID, principal: Staff, session: DbSession) -> None:
    await students.resend_welcome(session, principal, user_id)


@school_router.post("/students/{user_id}/send-password-reset", status_code=status.HTTP_202_ACCEPTED)
async def send_password_reset(
    user_id: uuid.UUID, principal: SchoolAdmin, session: DbSession
) -> None:
    await students.send_password_reset(session, principal, user_id)


@school_router.post("/students/{user_id}/suspend", response_model=StudentOut)
async def suspend_student(
    user_id: uuid.UUID, principal: SchoolAdmin, session: DbSession
) -> StudentOut:
    return await students.set_suspended(session, principal, user_id, suspended=True)


@school_router.post("/students/{user_id}/reactivate", response_model=StudentOut)
async def reactivate_student(
    user_id: uuid.UUID, principal: SchoolAdmin, session: DbSession
) -> StudentOut:
    return await students.set_suspended(session, principal, user_id, suspended=False)


@school_router.post("/students/{user_id}/leave", status_code=status.HTTP_204_NO_CONTENT)
async def leave_school(
    user_id: uuid.UUID, body: LeaveIn, principal: SchoolAdmin, session: DbSession
) -> None:
    await students.leave(session, principal, user_id, body.reason)


# --- invitation codes -------------------------------------------------------------------------


@school_router.get("/invitation-codes", response_model=Page[InvitationOut])
async def list_codes(
    principal: Staff,
    session: DbSession,
    limit: Limit = 50,
    cursor: Cursor = None,
    class_id: uuid.UUID | None = None,
    active: bool | None = None,
) -> Page[InvitationOut]:
    return await invitations.list_codes(
        session, principal, limit=limit, cursor=cursor, class_id=class_id, active=active
    )


@school_router.post(
    "/invitation-codes", response_model=InvitationOut, status_code=status.HTTP_201_CREATED
)
async def create_code(
    body: InvitationCreate, principal: Staff, session: DbSession
) -> InvitationOut:
    return await invitations.create_code(session, principal, body)


@school_router.get("/invitation-codes/{code_id}/uses", response_model=list[InvitationUseOut])
async def list_code_uses(
    code_id: uuid.UUID, principal: Staff, session: DbSession
) -> list[InvitationUseOut]:
    return await invitations.list_uses(session, principal, code_id)


@school_router.post("/invitation-codes/{code_id}/deactivate", response_model=InvitationOut)
async def deactivate_code(
    code_id: uuid.UUID, principal: Staff, session: DbSession
) -> InvitationOut:
    return await invitations.deactivate_code(session, principal, code_id)


@school_router.post(
    "/invitation-codes/{code_id}/regenerate",
    response_model=InvitationOut,
    status_code=status.HTTP_201_CREATED,
)
async def regenerate_code(
    code_id: uuid.UUID, body: InvitationRegenerate, principal: Staff, session: DbSession
) -> InvitationOut:
    return await invitations.regenerate_code(session, principal, code_id, body)


# --- CSV imports ------------------------------------------------------------------------------


@school_router.get("/imports/template", response_class=Response)
async def import_template(principal: Staff) -> Response:
    scope.require(principal, TeacherPermission.STUDENTS_IMPORT_CSV)
    return Response(
        content="\ufeff" + imports.TEMPLATE,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="modele-import-eleves.csv"'},
    )


@school_router.get("/imports", response_model=Page[ImportSummary])
async def list_imports(
    principal: Staff, session: DbSession, limit: Limit = 50, cursor: Cursor = None
) -> Page[ImportSummary]:
    return await imports.list_imports(session, principal, limit=limit, cursor=cursor)


@school_router.post("/imports", response_model=ImportOut, status_code=status.HTTP_201_CREATED)
async def upload_import(
    principal: Staff, session: DbSession, file: Annotated[UploadFile, File()]
) -> ImportOut:
    await hit("school_csv_upload", str(principal.user_id), limit=20, window_seconds=3600)
    raw = await file.read(imports.MAX_BYTES + 1)
    return await imports.upload(session, principal, file.filename or "import.csv", raw)


@school_router.get("/imports/{import_id}", response_model=ImportOut)
async def get_import(import_id: uuid.UUID, principal: Staff, session: DbSession) -> ImportOut:
    return await imports.get_import(session, principal, import_id)


@school_router.get("/imports/{import_id}/report", response_class=Response)
async def import_report(import_id: uuid.UUID, principal: Staff, session: DbSession) -> Response:
    return Response(
        content=await imports.report(session, principal, import_id),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="rapport-import.csv"'},
    )


@school_router.post(
    "/imports/{import_id}/confirm",
    response_model=ImportOut,
    status_code=status.HTTP_202_ACCEPTED,
)
async def confirm_import(
    import_id: uuid.UUID, body: ImportConfirmIn, principal: Staff, session: DbSession
) -> ImportOut:
    out = await imports.confirm(
        session,
        principal,
        import_id,
        skip_error_rows=body.skip_error_rows,
        guardian_consent_attested=body.guardian_consent_attested,
    )
    # The worker reads the import in its own transaction: commit before enqueueing.
    await session.commit()
    await enqueue("process_csv_import", str(import_id))
    return out


# --- teacher space ----------------------------------------------------------------------------


@teach_router.get("/classes", response_model=list[ClassOut])
async def my_classes(principal: Teacher, session: DbSession) -> list[ClassOut]:
    return await organization.teacher_classes(session, principal)


@teach_router.post("/classes", response_model=ClassOut, status_code=status.HTTP_201_CREATED)
async def open_class(body: TeacherClassCreate, principal: Teacher, session: DbSession) -> ClassOut:
    return await organization.teacher_create_class(session, principal, body)


@teach_router.get("/languages", response_model=list[str])
async def teach_languages(principal: Teacher, session: DbSession) -> list[str]:
    return await organization.school_languages(session, principal)


# --- follow-up (Phase 12, §30, §40): Parcours 1 only, own classes ----------------------------


@teach_router.get("/dashboard", response_model=follow.FollowDashboardOut)
async def teach_dashboard(principal: Teacher, session: DbSession) -> follow.FollowDashboardOut:
    return await follow.dashboard(session, principal)


@school_router.get("/follow", response_model=follow.FollowDashboardOut)
async def school_follow(principal: SchoolAdmin, session: DbSession) -> follow.FollowDashboardOut:
    return await follow.dashboard(session, principal)


@teach_router.get("/classes/{class_id}/follow", response_model=follow.ClassFollowOut)
@school_router.get("/classes/{class_id}/follow", response_model=follow.ClassFollowOut)
async def class_follow(
    class_id: uuid.UUID, principal: Staff, session: DbSession
) -> follow.ClassFollowOut:
    return await follow.class_follow(session, principal, class_id)


@teach_router.get(
    "/classes/{class_id}/students/{student_id}/follow", response_model=follow.StudentFollowOut
)
@school_router.get(
    "/classes/{class_id}/students/{student_id}/follow", response_model=follow.StudentFollowOut
)
async def student_follow(
    class_id: uuid.UUID, student_id: uuid.UUID, principal: Staff, session: DbSession
) -> follow.StudentFollowOut:
    return await follow.student_follow(session, principal, class_id, student_id)


# --- joining with a code ----------------------------------------------------------------------


@join_router.get("/auth/invitation-codes/{code}/preview", response_model=InvitationPreview)
async def preview_code(
    code: Annotated[str, Path(max_length=40)], request: Request, session: DbSession
) -> InvitationPreview:
    await hit("invite_preview_ip", _client_ip(request), limit=60, window_seconds=900)
    return await invitations.preview(session, code)


@join_router.post("/auth/join", response_model=JoinPendingOut, status_code=status.HTTP_201_CREATED)
async def join(body: JoinIn, request: Request, session: DbSession) -> JoinPendingOut:
    await hit("signup_ip", _client_ip(request), limit=30, window_seconds=3600)
    return await invitations.join_with_code(session, body, hash_identifier(_client_ip(request)))


@join_router.post("/me/join-class", response_model=JoinedOut)
async def join_class(
    body: JoinCodeIn, request: Request, principal: Student, session: DbSession
) -> JoinedOut:
    await hit("join_class", str(principal.user_id), limit=10, window_seconds=900)
    return await invitations.join_class(
        session, principal, body.code, hash_identifier(_client_ip(request))
    )


@join_router.get("/me/memberships", response_model=list[MembershipOut])
async def my_memberships(principal: Student, session: DbSession) -> list[MembershipOut]:
    return await service.my_memberships(session, principal)

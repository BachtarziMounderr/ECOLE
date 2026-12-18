"""Authentication and authorization dependencies (RBAC_MATRIX §3).

Order on every request: authenticated & active → must_change_password gate → MFA gate
(super-admin) → role → delegated permission → tenant (school_id from DB, never from the
request) → assignment/ownership (checked in services; out of scope = 404)."""

import contextlib
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.core.db import get_db
from app.core.errors import AppError, forbidden
from app.core.rls import set_rls_context
from app.core.security.tokens import TokenError, decode_access_token
from app.modules.identity.models import RefreshToken, User, UserRole, UserStatus
from app.modules.organization.models import (
    MembershipStatus,
    SchoolMembership,
    TeacherPermission,
    TeacherPermissionGrant,
)
from app.modules.schools.models import School, SchoolStatus

ACCESS_COOKIE = "__Host-access"
MFA_COOKIE = "__Host-mfa"

# Routes reachable while must_change_password is set (API_SPEC §1.2).
PASSWORD_CHANGE_ALLOWED = frozenset(
    {
        ("POST", "/api/v1/auth/first-login/password"),
        ("POST", "/api/v1/auth/logout"),
        ("GET", "/api/v1/me"),
    }
)


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    role: UserRole
    school_id: uuid.UUID | None
    session_family: uuid.UUID
    mfa: bool
    must_change_password: bool
    mfa_enabled: bool = False
    student_school_ids: tuple[uuid.UUID, ...] = ()
    permissions: frozenset[str] = field(default_factory=frozenset)

    @property
    def is_staff(self) -> bool:
        return self.role in (UserRole.SCHOOL_ADMIN, UserRole.TEACHER)

    def has_permission(self, permission: TeacherPermission) -> bool:
        if self.role == UserRole.SCHOOL_ADMIN:
            return True
        return self.role == UserRole.TEACHER and permission.value in self.permissions


async def apply_principal_context(session: AsyncSession, principal: Principal) -> None:
    await set_rls_context(
        session,
        role=principal.role.value,
        user_id=principal.user_id,
        school_id=principal.school_id,
        student_school_ids=principal.student_school_ids,
    )


@asynccontextmanager
async def elevated(session: AsyncSession, principal: Principal) -> AsyncIterator[None]:
    """Run a block under the 'system' RLS context, then restore the principal's context.

    Only for checks the service has already authorized and that must see across tenants
    (e-mail uniqueness, linking an existing learner account). Keep the block minimal."""
    await set_rls_context(session, role="system")
    try:
        yield
    except BaseException:
        # After a database error the transaction is aborted and the restore cannot run: it is
        # rolled back anyway (settings are transaction-local), and the original error must
        # surface instead of a secondary one.
        with contextlib.suppress(Exception):
            await apply_principal_context(session, principal)
        raise
    await apply_principal_context(session, principal)


async def load_principal(
    session: AsyncSession, user_id: uuid.UUID, session_family: uuid.UUID, mfa: bool
) -> Principal:
    """Load fresh authorization data from the DB (role/school are never trusted from the JWT
    alone: a suspended account or school is rejected immediately)."""
    await set_rls_context(session, role="system")
    user = await session.get(User, user_id)
    if user is None or user.status in (UserStatus.SUSPENDED, UserStatus.DELETED):
        raise AppError(401, "unauthenticated")
    if user.status == UserStatus.PENDING_ACTIVATION and not user.must_change_password:
        raise AppError(401, "unauthenticated")
    # The session must still be alive: logout, password change and refresh-reuse detection
    # revoke the family, which kills its access tokens immediately (not after 15 min).
    alive = await session.scalar(
        select(
            exists().where(
                RefreshToken.family_id == session_family,
                RefreshToken.user_id == user.id,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > utcnow(),
            )
        )
    )
    if not alive:
        raise AppError(401, "unauthenticated")
    if user.school_id is not None:
        school = await session.get(School, user.school_id)
        if school is None or school.status != SchoolStatus.ACTIVE:
            raise AppError(403, "school_suspended", "L'accès de votre établissement est suspendu.")
    student_school_ids: tuple[uuid.UUID, ...] = ()
    permissions: frozenset[str] = frozenset()
    if user.role == UserRole.STUDENT:
        rows = await session.execute(
            select(SchoolMembership.school_id)
            .join(School, School.id == SchoolMembership.school_id)
            .where(
                SchoolMembership.user_id == user.id,
                SchoolMembership.status == MembershipStatus.ACTIVE,
                School.status == SchoolStatus.ACTIVE,
            )
        )
        student_school_ids = tuple(rows.scalars().all())
    elif user.role == UserRole.TEACHER:
        rows = await session.execute(
            select(TeacherPermissionGrant.permission).where(
                TeacherPermissionGrant.teacher_id == user.id
            )
        )
        permissions = frozenset(str(p) for p in rows.scalars().all())
    principal = Principal(
        user_id=user.id,
        role=user.role,
        school_id=user.school_id,
        session_family=session_family,
        mfa=mfa,
        must_change_password=user.must_change_password,
        mfa_enabled=user.mfa_enabled_at is not None,
        student_school_ids=student_school_ids,
        permissions=permissions,
    )
    await apply_principal_context(session, principal)
    return principal


async def get_principal(
    request: Request, session: Annotated[AsyncSession, Depends(get_db, scope="function")]
) -> Principal:
    token = request.cookies.get(ACCESS_COOKIE)
    if not token:
        raise AppError(401, "unauthenticated")
    try:
        claims = decode_access_token(token)
    except TokenError as exc:
        raise AppError(401, exc.code) from exc
    if claims.kind != "access":
        raise AppError(401, "unauthenticated")
    principal = await load_principal(session, claims.user_id, claims.session_family, claims.mfa)
    if principal.must_change_password and (
        (request.method, request.url.path) not in PASSWORD_CHANGE_ALLOWED
    ):
        raise forbidden("password_change_required")
    if not principal.mfa and (
        principal.role == UserRole.SUPER_ADMIN
        or (principal.role == UserRole.SCHOOL_ADMIN and principal.mfa_enabled)
    ):
        raise forbidden("mfa_required")
    return principal


CurrentPrincipal = Annotated[Principal, Depends(get_principal)]
# scope="function": commit/rollback BEFORE the response is sent (never report success for a
# write that has not been committed; no race between a response and the next request).
DbSession = Annotated[AsyncSession, Depends(get_db, scope="function")]


def require_roles(*roles: UserRole) -> Callable[[Principal], Awaitable[Principal]]:
    allowed = frozenset(roles)

    async def _dependency(principal: CurrentPrincipal) -> Principal:
        if principal.role not in allowed:
            raise forbidden()
        return principal

    return _dependency


def require_permission(
    permission: TeacherPermission,
) -> Callable[[Principal], Awaitable[Principal]]:
    """School admins implicitly hold every delegable permission; teachers need a grant."""

    async def _dependency(principal: CurrentPrincipal) -> Principal:
        if not principal.has_permission(permission):
            raise forbidden()
        return principal

    return _dependency


SuperAdmin = Annotated[Principal, Depends(require_roles(UserRole.SUPER_ADMIN))]
SchoolAdmin = Annotated[Principal, Depends(require_roles(UserRole.SCHOOL_ADMIN))]
Staff = Annotated[Principal, Depends(require_roles(UserRole.SCHOOL_ADMIN, UserRole.TEACHER))]
Teacher = Annotated[Principal, Depends(require_roles(UserRole.TEACHER))]
Student = Annotated[Principal, Depends(require_roles(UserRole.STUDENT))]

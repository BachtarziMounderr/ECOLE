"""Split RLS read/write policies; guard privileged user columns (security review 2026-12-17).

- A student may READ their own memberships/enrollments/group rows but never write them
  (joining a school goes through the invitation-code service under the 'system' context).
- School staff may only write users of their school with role teacher/student, and only
  students linked by an ACTIVE membership.
- A trigger forbids changing role/school_id (platform only) and e-mail/password/MFA secret of
  another user (platform or the user themself only).

Revision ID: c3d4e5f6a7b8
Revises: ab13afe6964f
Create Date: 2026-12-17 20:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "c3d4e5f6a7b8"
down_revision: str | Sequence[str] | None = "ab13afe6964f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

STAFF = "(app_school_id() IS NOT NULL AND school_id = app_school_id())"
OWN = "(user_id = app_user_id())"

OWN_READ_ONLY = ("school_memberships", "class_enrollments", "group_members")

USERS_READ = (
    "app_is_platform() OR id = app_user_id() "
    "OR (app_school_id() IS NOT NULL AND (school_id = app_school_id() OR EXISTS ("
    "SELECT 1 FROM school_memberships m WHERE m.user_id = users.id "
    "AND m.school_id = app_school_id()))) "
    "OR (app_role() = 'student' AND school_id = ANY(app_student_school_ids()))"
)
USERS_WRITE = (
    "app_is_platform() OR id = app_user_id() "
    "OR (app_school_id() IS NOT NULL AND ("
    "(school_id = app_school_id() AND role::text IN ('teacher', 'student')) "
    "OR (role::text = 'student' AND EXISTS ("
    "SELECT 1 FROM school_memberships m WHERE m.user_id = users.id "
    "AND m.school_id = app_school_id() AND m.status::text = 'active'))))"
)

GUARD = """
CREATE OR REPLACE FUNCTION users_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF app_is_platform() THEN
    RETURN NEW;
  END IF;
  IF NEW.role IS DISTINCT FROM OLD.role OR NEW.school_id IS DISTINCT FROM OLD.school_id THEN
    RAISE EXCEPTION 'users_guard: role/school change requires platform context'
      USING ERRCODE = 'insufficient_privilege';
  END IF;
  IF NEW.id IS DISTINCT FROM app_user_id() AND (
       NEW.email IS DISTINCT FROM OLD.email
       OR NEW.password_hash IS DISTINCT FROM OLD.password_hash
       OR NEW.mfa_totp_secret_enc IS DISTINCT FROM OLD.mfa_totp_secret_enc
       OR NEW.mfa_enabled_at IS DISTINCT FROM OLD.mfa_enabled_at) THEN
    RAISE EXCEPTION 'users_guard: credentials of another user are immutable'
      USING ERRCODE = 'insufficient_privilege';
  END IF;
  RETURN NEW;
END $$
"""


def _split(table: str, read: str, write: str) -> None:
    op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
    op.execute(f"CREATE POLICY tenant_read ON {table} FOR SELECT USING ({read})")
    op.execute(f"CREATE POLICY tenant_insert ON {table} FOR INSERT WITH CHECK ({write})")
    op.execute(
        f"CREATE POLICY tenant_update ON {table} FOR UPDATE USING ({write}) WITH CHECK ({write})"
    )
    op.execute(f"CREATE POLICY tenant_delete ON {table} FOR DELETE USING ({write})")


def _unsplit(table: str, predicate: str) -> None:
    for name in ("tenant_read", "tenant_insert", "tenant_update", "tenant_delete"):
        op.execute(f"DROP POLICY IF EXISTS {name} ON {table}")
    op.execute(
        f"CREATE POLICY tenant_isolation ON {table} FOR ALL "
        f"USING ({predicate}) WITH CHECK ({predicate})"
    )


def upgrade() -> None:
    for table in OWN_READ_ONLY:
        _split(table, f"app_is_platform() OR {STAFF} OR {OWN}", f"app_is_platform() OR {STAFF}")
    _split("users", USERS_READ, USERS_WRITE)
    op.execute(GUARD)
    op.execute(
        "CREATE TRIGGER users_guard BEFORE UPDATE ON users "
        "FOR EACH ROW EXECUTE FUNCTION users_guard()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS users_guard ON users")
    op.execute("DROP FUNCTION IF EXISTS users_guard()")
    _unsplit("users", USERS_READ)
    for table in OWN_READ_ONLY:
        _unsplit(table, f"app_is_platform() OR {STAFF} OR {OWN}")

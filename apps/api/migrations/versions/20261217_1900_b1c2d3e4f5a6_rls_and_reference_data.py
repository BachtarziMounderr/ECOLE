"""Row-Level Security policies (defense in depth, DEC-030) and reference data.

Revision ID: b1c2d3e4f5a6
Revises: a69d178c733e
Create Date: 2026-12-17 19:00:00
"""

import json
import os
from collections.abc import Sequence

from alembic import op

revision: str = "b1c2d3e4f5a6"
down_revision: str | Sequence[str] | None = "a69d178c733e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = os.environ.get("DB_APP_USER", "lingua_app")

HELPERS = """
CREATE OR REPLACE FUNCTION app_role() RETURNS text LANGUAGE sql STABLE AS
$$ SELECT coalesce(current_setting('app.role', true), '') $$;
CREATE OR REPLACE FUNCTION app_user_id() RETURNS uuid LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('app.user_id', true), '')::uuid $$;
CREATE OR REPLACE FUNCTION app_school_id() RETURNS uuid LANGUAGE sql STABLE AS
$$ SELECT nullif(current_setting('app.school_id', true), '')::uuid $$;
CREATE OR REPLACE FUNCTION app_student_school_ids() RETURNS uuid[] LANGUAGE sql STABLE AS
$$ SELECT coalesce(
     string_to_array(nullif(current_setting('app.student_school_ids', true), ''), ',')::uuid[],
     '{}'::uuid[]) $$;
-- 'system' = trusted internal operations (auth flows, background jobs), set explicitly in code.
CREATE OR REPLACE FUNCTION app_is_platform() RETURNS boolean LANGUAGE sql STABLE AS
$$ SELECT app_role() IN ('super_admin', 'system') $$;
"""

STAFF = "(app_school_id() IS NOT NULL AND school_id = app_school_id())"
STUDENT_SCHOOL = "(app_role() = 'student' AND school_id = ANY(app_student_school_ids()))"
OWN = "(user_id = app_user_id())"

# table -> USING/WITH CHECK predicate
POLICIES: dict[str, str] = {
    "schools": "app_is_platform() OR id = app_school_id() "
    "OR (app_role() = 'student' AND id = ANY(app_student_school_ids()))",
    "school_languages": f"app_is_platform() OR {STAFF} OR {STUDENT_SCHOOL}",
    "school_memberships": f"app_is_platform() OR {STAFF} OR {OWN}",
    "teacher_permissions": f"app_is_platform() OR {STAFF}",
    "classes": f"app_is_platform() OR {STAFF} OR {STUDENT_SCHOOL}",
    "class_teachers": f"app_is_platform() OR {STAFF} OR {STUDENT_SCHOOL}",
    "groups": f"app_is_platform() OR {STAFF} OR {STUDENT_SCHOOL}",
    "class_enrollments": f"app_is_platform() OR {STAFF} OR {OWN}",
    "group_members": f"app_is_platform() OR {STAFF} OR {OWN}",
    "invitation_codes": f"app_is_platform() OR {STAFF}",
    "invitation_code_uses": f"app_is_platform() OR {STAFF}",
    "refresh_tokens": f"app_is_platform() OR {OWN}",
    "one_time_tokens": f"app_is_platform() OR {OWN}",
    "mfa_recovery_codes": f"app_is_platform() OR {OWN}",
    "users": (
        "app_is_platform() OR id = app_user_id() "
        "OR (app_school_id() IS NOT NULL AND (school_id = app_school_id() OR EXISTS ("
        "SELECT 1 FROM school_memberships m WHERE m.user_id = users.id "
        "AND m.school_id = app_school_id()))) "
        "OR (app_role() = 'student' AND school_id = ANY(app_student_school_ids()))"
    ),
}

CEFR = [
    ("A1", 1, "Découverte", "Comprendre et utiliser des expressions familières et quotidiennes."),
    ("A2", 2, "Survie", "Communiquer lors de tâches simples et habituelles."),
    ("B1", 3, "Seuil", "Se débrouiller dans la plupart des situations rencontrées en voyage."),
    ("B2", 4, "Avancé", "Communiquer avec aisance et spontanéité sur des sujets variés."),
    ("C1", 5, "Autonome", "S'exprimer couramment et de façon structurée sur des sujets complexes."),
    ("C2", 6, "Maîtrise", "Comprendre sans effort pratiquement tout ce qui est lu ou entendu."),
]

DEFAULT_SETTINGS: dict[str, object] = {
    "lesson_pass_threshold": 70,
    "level_up_threshold": 90,
    "level_down_threshold": 50,
    "level_window_lessons": 5,
    "level_window_conversations": 3,
    "bridge_lookback_days": 14,
    "ai_daily_messages_per_user": 60,
    "conversation_retention_months": 12,
}


def upgrade() -> None:
    # Runtime role: DML only (no DDL, no BYPASSRLS). Re-asserted here so that a recreated
    # schema keeps working; future tables inherit through default privileges.
    op.execute(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}")
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {APP_ROLE}")
    op.execute(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {APP_ROLE}")
    op.execute(
        "ALTER DEFAULT PRIVILEGES IN SCHEMA public "
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {APP_ROLE}"
    )
    op.execute(
        f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO {APP_ROLE}"
    )
    for statement in HELPERS.split(";\n"):
        if statement.strip():
            op.execute(statement)
    for table, predicate in POLICIES.items():
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} FOR ALL "
            f"USING ({predicate}) WITH CHECK ({predicate})"
        )
    # Audit log: append-only for the application role; readable by platform / own school.
    op.execute("ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY audit_read ON audit_logs FOR SELECT "
        "USING (app_is_platform() OR (app_role() = 'school_admin' AND school_id = app_school_id()))"
    )
    op.execute("CREATE POLICY audit_insert ON audit_logs FOR INSERT WITH CHECK (true)")
    op.execute(f"REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs FROM {APP_ROLE}")

    op.execute(
        "INSERT INTO languages (code, name_fr, native_name, is_active) VALUES "
        "('en', 'Anglais', 'English', true), ('de', 'Allemand', 'Deutsch', true)"
    )
    values = ", ".join(
        f"('{c}', {r}, '{lbl}', '{d.replace(chr(39), chr(39) * 2)}')" for c, r, lbl, d in CEFR
    )
    op.execute(f"INSERT INTO cefr_levels (code, rank, label_fr, description_fr) VALUES {values}")
    for key, value in DEFAULT_SETTINGS.items():
        op.execute(
            f"INSERT INTO platform_settings (key, value) VALUES ('{key}', '{json.dumps(value)}')"
        )


def downgrade() -> None:
    op.execute("DELETE FROM platform_settings")
    op.execute("DELETE FROM cefr_levels")
    op.execute("DELETE FROM languages")
    op.execute(f"GRANT UPDATE, DELETE, TRUNCATE ON audit_logs TO {APP_ROLE}")
    op.execute("DROP POLICY IF EXISTS audit_insert ON audit_logs")
    op.execute("DROP POLICY IF EXISTS audit_read ON audit_logs")
    op.execute("ALTER TABLE audit_logs DISABLE ROW LEVEL SECURITY")
    for table in POLICIES:
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON {table}")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    for fn in (
        "app_is_platform",
        "app_student_school_ids",
        "app_school_id",
        "app_user_id",
        "app_role",
    ):
        op.execute(f"DROP FUNCTION IF EXISTS {fn}()")

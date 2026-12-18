"""csv import confirmer (consent attestation, DEC-040); learner_languages write policies

Revision ID: c2a7e4f1d9b3
Revises: be111080f306
Create Date: 2026-12-18 09:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c2a7e4f1d9b3"
down_revision: str | None = "be111080f306"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

LINKED_STUDENT = (
    "(app_school_id() IS NOT NULL AND EXISTS (SELECT 1 FROM school_memberships m "
    "WHERE m.user_id = learner_languages.user_id AND m.school_id = app_school_id() "
    "AND m.status::text = 'active'))"
)
OWNER = "(app_is_platform() OR user_id = app_user_id())"
STAFF_OR_OWNER = f"(app_is_platform() OR user_id = app_user_id() OR {LINKED_STUDENT})"


def upgrade() -> None:
    op.add_column("csv_imports", sa.Column("confirmed_by", sa.UUID(), nullable=True))
    op.create_foreign_key(
        op.f("fk_csv_imports_confirmed_by_users"), "csv_imports", "users", ["confirmed_by"], ["id"]
    )
    # A learner's levels are their own: the school's staff may read them and add a missing
    # class language at enrolment, never change or delete them (DEC-006).
    op.execute("DROP POLICY tenant_isolation ON learner_languages")
    op.execute(f"CREATE POLICY ll_select ON learner_languages FOR SELECT USING {STAFF_OR_OWNER}")
    op.execute(
        f"CREATE POLICY ll_insert ON learner_languages FOR INSERT WITH CHECK {STAFF_OR_OWNER}"
    )
    op.execute(
        f"CREATE POLICY ll_update ON learner_languages FOR UPDATE USING {OWNER} WITH CHECK {OWNER}"
    )
    op.execute(f"CREATE POLICY ll_delete ON learner_languages FOR DELETE USING {OWNER}")


def downgrade() -> None:
    for name in ("ll_select", "ll_insert", "ll_update", "ll_delete"):
        op.execute(f"DROP POLICY {name} ON learner_languages")
    op.execute(
        f"CREATE POLICY tenant_isolation ON learner_languages FOR ALL "
        f"USING {STAFF_OR_OWNER} WITH CHECK {STAFF_OR_OWNER}"
    )
    op.drop_constraint(op.f("fk_csv_imports_confirmed_by_users"), "csv_imports", type_="foreignkey")
    op.drop_column("csv_imports", "confirmed_by")

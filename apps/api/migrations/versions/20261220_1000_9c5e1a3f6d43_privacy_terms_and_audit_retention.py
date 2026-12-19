"""privacy: accepted policy version on users, audit log retention purge (REQ-PRIV-003/006)

`users.terms_version` / `terms_accepted_at` record which privacy policy version a learner
accepted at signup (loi 18-07). `purge_audit_logs(before)` deletes audit entries older than the
retention window (12 months, platform setting `audit_retention_months`): the app role keeps no
UPDATE/DELETE right on the append-only table, only this narrow function.

Revision ID: 9c5e1a3f6d43
Revises: 8b4d0f2e5c32
Create Date: 2026-12-20 10:00:00.000000

"""

import os
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "9c5e1a3f6d43"
down_revision: str | Sequence[str] | None = "8b4d0f2e5c32"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = os.environ.get("DB_APP_USER", "lingua_app")
NAME = "purge_audit_logs(timestamptz)"

FUNCTION = """
CREATE OR REPLACE FUNCTION purge_audit_logs(p_before timestamptz) RETURNS integer
LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
  removed integer;
BEGIN
  IF p_before > now() - interval '30 days' THEN
    RAISE EXCEPTION 'audit retention below 30 days refused';
  END IF;
  DELETE FROM audit_logs WHERE created_at < p_before;
  GET DIAGNOSTICS removed = ROW_COUNT;
  RETURN removed;
END;
$$;
"""


def upgrade() -> None:
    op.add_column("users", sa.Column("terms_version", sa.String(length=20), nullable=True))
    op.add_column(
        "users", sa.Column("terms_accepted_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.execute(FUNCTION)
    op.execute(f"REVOKE ALL ON FUNCTION {NAME} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {NAME} TO {APP_ROLE}")


def downgrade() -> None:
    op.execute(f"DROP FUNCTION IF EXISTS {NAME}")
    op.drop_column("users", "terms_accepted_at")
    op.drop_column("users", "terms_version")

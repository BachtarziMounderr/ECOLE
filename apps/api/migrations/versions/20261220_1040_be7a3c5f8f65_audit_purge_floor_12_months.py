"""audit: the purge function refuses anything newer than 12 months (REQ-PRIV-003)

Security review: with a 30-day floor, a compromised app role could erase most of the audit
trail through `purge_audit_logs`. The floor is now the required retention itself.

Revision ID: be7a3c5f8f65
Revises: ad6f2b4e7e54
Create Date: 2026-12-20 10:40:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "be7a3c5f8f65"
down_revision: str | Sequence[str] | None = "ad6f2b4e7e54"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TEMPLATE = """
CREATE OR REPLACE FUNCTION purge_audit_logs(p_before timestamptz) RETURNS integer
LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path = pg_catalog, public, pg_temp AS $$
DECLARE
  removed integer;
BEGIN
  -- One day of slack: now() is the start of the caller's transaction.
  IF p_before > now() - interval '{floor}' + interval '1 day' THEN
    RAISE EXCEPTION 'audit retention below {floor} refused';
  END IF;
  DELETE FROM audit_logs WHERE created_at < p_before;
  GET DIAGNOSTICS removed = ROW_COUNT;
  RETURN removed;
END;
$$;
"""


def upgrade() -> None:
    op.execute(TEMPLATE.format(floor="12 months"))


def downgrade() -> None:
    op.execute(TEMPLATE.format(floor="30 days"))

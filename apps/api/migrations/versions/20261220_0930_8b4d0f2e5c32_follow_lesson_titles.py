"""follow: lesson titles read through the follow guards (KI-028)

The lesson titles of a class's follow-up were read with the school's content rights: a library
course whose access was withdrawn while still assigned lost its lessons from the list while
their results still counted. They are now read through `follow_class_lessons`, like the
results themselves.

Revision ID: 8b4d0f2e5c32
Revises: 7a3c9e1d4b21
Create Date: 2026-12-20 09:30:00.000000

"""

import os
from collections.abc import Sequence

from alembic import op

revision: str = "8b4d0f2e5c32"
down_revision: str | Sequence[str] | None = "7a3c9e1d4b21"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = os.environ.get("DB_APP_USER", "lingua_app")
SAFE_PATH = "pg_catalog, public, pg_temp"
DEFINER = f"LANGUAGE sql STABLE SECURITY DEFINER SET search_path = {SAFE_PATH}"
NAME = "follow_lesson_titles(uuid)"

FUNCTION = f"""
CREATE OR REPLACE FUNCTION follow_lesson_titles(p_class uuid)
RETURNS TABLE (lesson_id uuid, title text, course_title text) {DEFINER} AS $$
  SELECT l.id, l.title::text, co.title::text
  FROM lessons l
  JOIN courses co ON co.id = l.course_id
  WHERE l.id IN (SELECT x.lesson_id FROM follow_class_lessons(p_class) x)
  ORDER BY co.title, l.position
$$;
"""


def upgrade() -> None:
    op.execute(FUNCTION)
    op.execute(f"REVOKE ALL ON FUNCTION {NAME} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {NAME} TO {APP_ROLE}")


def downgrade() -> None:
    op.execute(f"DROP FUNCTION IF EXISTS {NAME}")

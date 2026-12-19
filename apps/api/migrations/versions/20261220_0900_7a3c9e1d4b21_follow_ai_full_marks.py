"""follow: free answers given full marks by the AI, for the teacher to re-read (KI-022)

A learner's free text is graded by the model from criteria it judges; a text written to
manipulate the model could get full marks despite the "data only" framing (DEC-069). Staff
following a class now see those answers (Parcours 1 only, their own classes, 90 days) so they
can re-read them. Same guards as the other follow functions: `app_can_follow_class`, school of
the class, active students, published lessons assigned to the class.

Revision ID: 7a3c9e1d4b21
Revises: 5ca700a574f2
Create Date: 2026-12-20 09:00:00.000000

"""

import os
from collections.abc import Sequence

from alembic import op

revision: str = "7a3c9e1d4b21"
down_revision: str | Sequence[str] | None = "5ca700a574f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = os.environ.get("DB_APP_USER", "lingua_app")
SAFE_PATH = "pg_catalog, public, pg_temp"
DEFINER = f"LANGUAGE sql STABLE SECURITY DEFINER SET search_path = {SAFE_PATH}"
NAME = "follow_ai_full_marks(uuid, timestamptz)"

FUNCTION = f"""
CREATE OR REPLACE FUNCTION follow_ai_full_marks(p_class uuid, p_since timestamptz)
RETURNS TABLE (attempt_id uuid, user_id uuid, exercise_id uuid, lesson_id uuid,
               question text, answer text, in_assessment boolean,
               answered_at timestamptz) {DEFINER} AS $$
  SELECT ea.id, ea.user_id, ea.exercise_id, ex.lesson_id,
         left(coalesce(ex.prompt->>'instructions', ex.prompt->>'text', ''), 500),
         left(coalesce(ea.answer->>'text', ''), 2000),
         ea.assessment_attempt_id IS NOT NULL, ea.answered_at
  FROM exercise_attempts ea
  JOIN exercises ex ON ex.id = ea.exercise_id
  JOIN classes c ON c.id = p_class
  WHERE ea.school_id = c.school_id AND ex.type = 'free_text'
    AND ea.ai_feedback IS NOT NULL AND ea.score >= 0.999 AND ea.answered_at >= p_since
    AND ea.user_id IN (SELECT s.user_id FROM follow_class_students(p_class) s)
    AND ex.lesson_id IN (SELECT x.lesson_id FROM follow_class_lessons(p_class) x)
  ORDER BY ea.answered_at DESC
  LIMIT 50
$$;
"""


def upgrade() -> None:
    op.execute(FUNCTION)
    op.execute(f"REVOKE ALL ON FUNCTION {NAME} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {NAME} TO {APP_ROLE}")


def downgrade() -> None:
    op.execute(f"DROP FUNCTION IF EXISTS {NAME}")

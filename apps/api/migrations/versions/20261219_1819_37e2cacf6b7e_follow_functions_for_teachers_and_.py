"""follow functions for teachers and school admins

Phase 12 (§30, DEC-007, DATABASE_SCHEMA §8). Staff never read learners' personal tables
(`lesson_progress`, `assessment_attempts`, `exercise_attempts`, `learner_notions`,
`review_events`, `level_*`) directly: these SECURITY DEFINER functions return **Parcours 1
data of one class only** — its active students, the lessons of the courses assigned to it,
the notions of those lessons, events in the school's context — and only when the caller is a
teacher assigned to the class or an administrator of its school. Nothing from Parcours 2
(conversations, conversation reviews, communication-path level proposals) is ever returned.

Revision ID: 37e2cacf6b7e
Revises: a85c962ef8b1
Create Date: 2026-12-19 18:19:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "37e2cacf6b7e"
down_revision: str | Sequence[str] | None = "a85c962ef8b1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DEFINER = "LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public"

FUNCTIONS = f"""
-- The caller may follow this class: a teacher assigned to it (active class), or an
-- administrator of its school. Tenant from the session context, never from the request.
CREATE OR REPLACE FUNCTION app_can_follow_class(p_class uuid) RETURNS boolean {DEFINER} AS $$
  SELECT EXISTS (
    SELECT 1 FROM classes c
    WHERE c.id = p_class
      AND c.school_id = app_school_id()
      AND (
        app_role() = 'school_admin'
        OR (app_role() = 'teacher' AND c.status = 'active' AND EXISTS (
              SELECT 1 FROM class_teachers ct
              WHERE ct.class_id = c.id AND ct.teacher_id = app_user_id()))
      )
  )
$$;

CREATE OR REPLACE FUNCTION follow_class_students(p_class uuid)
RETURNS TABLE (user_id uuid) {DEFINER} AS $$
  SELECT e.user_id FROM class_enrollments e
  WHERE e.class_id = p_class AND e.status = 'active' AND app_can_follow_class(p_class)
$$;

CREATE OR REPLACE FUNCTION follow_class_lessons(p_class uuid)
RETURNS TABLE (lesson_id uuid) {DEFINER} AS $$
  SELECT DISTINCT l.id FROM course_assignments a
  JOIN lessons l ON l.course_id = a.course_id
  WHERE a.class_id = p_class AND l.status = 'published' AND app_can_follow_class(p_class)
$$;

CREATE OR REPLACE FUNCTION follow_lesson_progress(p_class uuid)
RETURNS TABLE (user_id uuid, lesson_id uuid, status text, best_score float, last_score float,
               attempts int, validated_at timestamptz, updated_at timestamptz) {DEFINER} AS $$
  SELECT lp.user_id, lp.lesson_id, lp.status::text, lp.best_score, lp.last_score,
         lp.attempts, lp.validated_at, lp.updated_at
  FROM lesson_progress lp
  JOIN classes c ON c.id = p_class
  WHERE lp.school_id = c.school_id
    AND lp.user_id IN (SELECT s.user_id FROM follow_class_students(p_class) s)
    AND lp.lesson_id IN (SELECT x.lesson_id FROM follow_class_lessons(p_class) x)
$$;

CREATE OR REPLACE FUNCTION follow_assessments(p_class uuid)
RETURNS TABLE (user_id uuid, lesson_id uuid, score float, passed boolean,
               submitted_at timestamptz) {DEFINER} AS $$
  SELECT a.user_id, a.lesson_id, a.score, a.passed, a.submitted_at
  FROM assessment_attempts a
  JOIN classes c ON c.id = p_class
  WHERE a.school_id = c.school_id AND a.status = 'scored' AND a.submitted_at IS NOT NULL
    AND a.user_id IN (SELECT s.user_id FROM follow_class_students(p_class) s)
    AND a.lesson_id IN (SELECT x.lesson_id FROM follow_class_lessons(p_class) x)
$$;

CREATE OR REPLACE FUNCTION follow_exercise_attempts(p_class uuid, p_since timestamptz)
RETURNS TABLE (user_id uuid, exercise_id uuid, lesson_id uuid, score float,
               answered_at timestamptz) {DEFINER} AS $$
  SELECT ea.user_id, ea.exercise_id, ex.lesson_id, ea.score, ea.answered_at
  FROM exercise_attempts ea
  JOIN exercises ex ON ex.id = ea.exercise_id
  JOIN classes c ON c.id = p_class
  WHERE ea.school_id = c.school_id AND ea.score IS NOT NULL AND ea.answered_at >= p_since
    AND ea.user_id IN (SELECT s.user_id FROM follow_class_students(p_class) s)
    AND ex.lesson_id IN (SELECT x.lesson_id FROM follow_class_lessons(p_class) x)
$$;

-- Notions taught by the class's lessons (never the learner's personal notions).
CREATE OR REPLACE FUNCTION follow_class_notions(p_class uuid)
RETURNS TABLE (notion_id uuid) {DEFINER} AS $$
  SELECT DISTINCT en.notion_id FROM exercise_notions en
  JOIN exercises ex ON ex.id = en.exercise_id
  WHERE ex.lesson_id IN (SELECT x.lesson_id FROM follow_class_lessons(p_class) x)
$$;

CREATE OR REPLACE FUNCTION follow_notion_states(p_class uuid)
RETURNS TABLE (user_id uuid, notion_id uuid, status text, due_at timestamptz, lapses int,
               last_reviewed_at timestamptz) {DEFINER} AS $$
  SELECT ln.user_id, ln.notion_id, ln.status::text, ln.due_at, ln.lapses, ln.last_reviewed_at
  FROM learner_notions ln
  WHERE ln.user_id IN (SELECT s.user_id FROM follow_class_students(p_class) s)
    AND ln.notion_id IN (SELECT n.notion_id FROM follow_class_notions(p_class) n)
$$;

-- Reviews of the class's notions, conversation events excluded (DEC-007).
CREATE OR REPLACE FUNCTION follow_reviews(p_class uuid, p_since timestamptz)
RETURNS TABLE (user_id uuid, notion_id uuid, outcome text, reviewed_at timestamptz)
{DEFINER} AS $$
  SELECT re.user_id, ln.notion_id, re.outcome, re.reviewed_at
  FROM review_events re
  JOIN learner_notions ln ON ln.id = re.learner_notion_id
  WHERE re.reviewed_at >= p_since AND re.source::text <> 'conversation'
    AND re.user_id IN (SELECT s.user_id FROM follow_class_students(p_class) s)
    AND ln.notion_id IN (SELECT n.notion_id FROM follow_class_notions(p_class) n)
$$;

-- Level proposals and changes of the class language coming from Parcours 1 only.
CREATE OR REPLACE FUNCTION follow_level_history(p_class uuid)
RETURNS TABLE (user_id uuid, kind text, direction text, from_level text, to_level text,
               status text, occurred_at timestamptz) {DEFINER} AS $$
  SELECT p.user_id, 'proposal', p.direction::text, p.from_level, p.to_level, p.status::text,
         coalesce(p.decided_at, p.created_at)
  FROM level_proposals p JOIN classes c ON c.id = p_class
  WHERE p.path = 'school' AND p.language_code = c.language_code
    AND p.user_id IN (SELECT s.user_id FROM follow_class_students(p_class) s)
  UNION ALL
  SELECT ch.user_id, 'change', ch.reason::text, ch.from_level, ch.to_level, NULL, ch.changed_at
  FROM level_changes ch
  JOIN level_proposals p ON p.id = ch.proposal_id
  JOIN classes c ON c.id = p_class
  WHERE p.path = 'school' AND ch.language_code = c.language_code
    AND ch.user_id IN (SELECT s.user_id FROM follow_class_students(p_class) s)
$$;

-- Personal level of the class's students in the class language (P1 follow-up).
CREATE OR REPLACE FUNCTION follow_levels(p_class uuid)
RETURNS TABLE (user_id uuid, level text) {DEFINER} AS $$
  SELECT ll.user_id, ll.level FROM learner_languages ll JOIN classes c ON c.id = p_class
  WHERE ll.language_code = c.language_code
    AND ll.user_id IN (SELECT s.user_id FROM follow_class_students(p_class) s)
$$;
"""

NAMES = (
    "follow_levels(uuid)",
    "follow_level_history(uuid)",
    "follow_reviews(uuid, timestamptz)",
    "follow_notion_states(uuid)",
    "follow_class_notions(uuid)",
    "follow_exercise_attempts(uuid, timestamptz)",
    "follow_assessments(uuid)",
    "follow_lesson_progress(uuid)",
    "follow_class_lessons(uuid)",
    "follow_class_students(uuid)",
    "app_can_follow_class(uuid)",
)


OWN = "app_is_platform() OR user_id = app_user_id()"


def upgrade() -> None:
    # §32 / REQ-HIST-004: notions forgotten, append-only like review_events.
    op.create_table(
        "notion_lapses",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("learner_notion_id", sa.UUID(), nullable=False),
        sa.Column("review_event_id", sa.UUID(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["learner_notion_id"],
            ["learner_notions.id"],
            name=op.f("fk_notion_lapses_learner_notion_id_learner_notions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["review_event_id"],
            ["review_events.id"],
            name=op.f("fk_notion_lapses_review_event_id_review_events"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_notion_lapses_user_id_users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notion_lapses")),
        sa.UniqueConstraint("review_event_id", name=op.f("uq_notion_lapses_review_event_id")),
    )
    op.create_index(
        "ix_notion_lapses_user_occurred", "notion_lapses", ["user_id", "occurred_at"], unique=False
    )
    op.execute("ALTER TABLE notion_lapses ENABLE ROW LEVEL SECURITY")
    op.execute(f"CREATE POLICY owner_read ON notion_lapses FOR SELECT USING ({OWN})")
    op.execute(f"CREATE POLICY owner_insert ON notion_lapses FOR INSERT WITH CHECK ({OWN})")
    # asyncpg runs one statement per call.
    for statement in FUNCTIONS.split("$$;"):
        if statement.strip():
            op.execute(statement + "$$")


def downgrade() -> None:
    for name in NAMES:
        op.execute(f"DROP FUNCTION IF EXISTS {name}")
    op.drop_index("ix_notion_lapses_user_occurred", table_name="notion_lapses")
    op.drop_table("notion_lapses")

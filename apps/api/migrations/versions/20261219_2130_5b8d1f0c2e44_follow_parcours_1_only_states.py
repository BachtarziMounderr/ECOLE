"""follow: Parcours 1 only notion states and levels, hardened functions

Security review of Phase 12 (DEC-075). `learner_notions` is one SRS projection fed by both
paths: a class notion used (or failed) in an AI conversation changes its status, due date and
lapses. Staff now get the **non-conversation events** of the class's notions
(`follow_notion_events`) and the backend replays them with the pure SRS engine, so nothing a
teacher sees is derived from Parcours 2. `follow_levels` no longer shows a level reached through
a communication-path proposal: it shows the level held before those changes. Every follow
function gets a fixed `search_path` (pg_temp last) and is executable by the app role only.

Revision ID: 5b8d1f0c2e44
Revises: 37e2cacf6b7e
Create Date: 2026-12-19 21:30:00.000000

"""

import os
from collections.abc import Sequence

from alembic import op

revision: str = "5b8d1f0c2e44"
down_revision: str | Sequence[str] | None = "37e2cacf6b7e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = os.environ.get("DB_APP_USER", "lingua_app")
SAFE_PATH = "pg_catalog, public, pg_temp"
DEFINER = f"LANGUAGE sql STABLE SECURITY DEFINER SET search_path = {SAFE_PATH}"

EVENTS = f"""
CREATE OR REPLACE FUNCTION follow_notion_events(p_class uuid)
RETURNS TABLE (user_id uuid, notion_id uuid, learner_notion_id uuid, first_seen_at timestamptz,
               suspended boolean, base_difficulty smallint, event_id uuid,
               reviewed_at timestamptz, source text, exercise_type text, correct boolean,
               partial_score float, response_time_ms int, hint_used boolean, self_rating text,
               signal text) {DEFINER} AS $$
  SELECT ln.user_id, ln.notion_id, ln.id, ln.first_seen_at, ln.suspended_at IS NOT NULL,
         n.base_difficulty, re.id, re.reviewed_at, re.source::text, re.exercise_type,
         re.correct, re.partial_score, re.response_time_ms, re.hint_used, re.self_rating,
         re.signal
  FROM learner_notions ln
  JOIN notions n ON n.id = ln.notion_id
  LEFT JOIN review_events re
    ON re.learner_notion_id = ln.id AND re.source::text <> 'conversation'
  WHERE ln.user_id IN (SELECT s.user_id FROM follow_class_students(p_class) s)
    AND ln.notion_id IN (SELECT x.notion_id FROM follow_class_notions(p_class) x)
$$
"""

# The level held before the communication-path changes made since the last school-path change
# (a change whose proposal is gone counts as communication: the conservative choice).
LEVELS = f"""
CREATE OR REPLACE FUNCTION follow_levels(p_class uuid)
RETURNS TABLE (user_id uuid, level text) {DEFINER} AS $$
  SELECT ll.user_id,
         CASE WHEN ll.level_source::text = 'level_change' THEN coalesce((
           SELECT ch.from_level FROM level_changes ch
           LEFT JOIN level_proposals p ON p.id = ch.proposal_id
           WHERE ch.user_id = ll.user_id AND ch.language_code = ll.language_code
             AND coalesce(p.path::text, 'communication') <> 'school'
             AND ch.changed_at > coalesce((
               SELECT max(c2.changed_at) FROM level_changes c2
               JOIN level_proposals p2 ON p2.id = c2.proposal_id
               WHERE c2.user_id = ll.user_id AND c2.language_code = ll.language_code
                 AND p2.path::text = 'school'), '-infinity'::timestamptz)
           ORDER BY ch.changed_at, ch.id LIMIT 1), ll.level)
         ELSE ll.level END
  FROM learner_languages ll JOIN classes c ON c.id = p_class
  WHERE ll.language_code = c.language_code
    AND ll.user_id IN (SELECT s.user_id FROM follow_class_students(p_class) s)
$$
"""

OLD_LEVELS = """
CREATE OR REPLACE FUNCTION follow_levels(p_class uuid)
RETURNS TABLE (user_id uuid, level text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT ll.user_id, ll.level FROM learner_languages ll JOIN classes c ON c.id = p_class
  WHERE ll.language_code = c.language_code
    AND ll.user_id IN (SELECT s.user_id FROM follow_class_students(p_class) s)
$$
"""

OLD_STATES = """
CREATE OR REPLACE FUNCTION follow_notion_states(p_class uuid)
RETURNS TABLE (user_id uuid, notion_id uuid, status text, due_at timestamptz, lapses int,
               last_reviewed_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT ln.user_id, ln.notion_id, ln.status::text, ln.due_at, ln.lapses, ln.last_reviewed_at
  FROM learner_notions ln
  WHERE ln.user_id IN (SELECT s.user_id FROM follow_class_students(p_class) s)
    AND ln.notion_id IN (SELECT n.notion_id FROM follow_class_notions(p_class) n)
$$
"""

KEPT = (
    "app_can_follow_class(uuid)",
    "follow_class_students(uuid)",
    "follow_class_lessons(uuid)",
    "follow_lesson_progress(uuid)",
    "follow_assessments(uuid)",
    "follow_exercise_attempts(uuid, timestamptz)",
    "follow_class_notions(uuid)",
    "follow_reviews(uuid, timestamptz)",
    "follow_level_history(uuid)",
)


def _restrict(name: str) -> None:
    op.execute(f"REVOKE ALL ON FUNCTION {name} FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION {name} TO {APP_ROLE}")


def upgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS follow_notion_states(uuid)")
    op.execute(EVENTS)
    op.execute(LEVELS)
    for name in KEPT:
        op.execute(f"ALTER FUNCTION {name} SET search_path = {SAFE_PATH}")
    for name in (*KEPT, "follow_notion_events(uuid)", "follow_levels(uuid)"):
        _restrict(name)


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS follow_notion_events(uuid)")
    op.execute(OLD_LEVELS)
    op.execute(OLD_STATES)
    for name in (*KEPT, "follow_levels(uuid)", "follow_notion_states(uuid)"):
        op.execute(f"ALTER FUNCTION {name} SET search_path = public")
        op.execute(f"GRANT EXECUTE ON FUNCTION {name} TO PUBLIC")

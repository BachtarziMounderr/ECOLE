"""learner read policies on content

A learner reads a course only when it is published and assigned to a class (or to a group of
it) where they are actively enrolled, in a school where their membership is active (DEC-008,
DEC-067). Each policy leans on the previous table's, so the whole chain inherits that rule:
assignments → courses → published lessons → blocks, published exercises, PDFs shown in a block.

Revision ID: 877120b3a96a
Revises: 4469e42dcbf0
Create Date: 2026-12-18 18:13:00

"""

from collections.abc import Sequence

from alembic import op

revision: str = "877120b3a96a"
down_revision: str | Sequence[str] | None = "4469e42dcbf0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

LEARNER = "app_role() = 'student'"
POLICIES: dict[str, str] = {
    "course_assignments": (
        f"{LEARNER} AND school_id = ANY(app_student_school_ids()) "
        "AND EXISTS (SELECT 1 FROM class_enrollments e JOIN classes c ON c.id = e.class_id "
        "WHERE e.class_id = course_assignments.class_id AND e.user_id = app_user_id() "
        "AND e.status = 'active' AND c.status = 'active') "
        "AND (group_id IS NULL OR EXISTS (SELECT 1 FROM group_members g "
        "WHERE g.group_id = course_assignments.group_id AND g.user_id = app_user_id()))"
    ),
    "courses": (
        f"{LEARNER} AND status = 'published' "
        "AND EXISTS (SELECT 1 FROM course_assignments a WHERE a.course_id = courses.id)"
    ),
    "lessons": (
        f"{LEARNER} AND status = 'published' "
        "AND EXISTS (SELECT 1 FROM courses c WHERE c.id = lessons.course_id)"
    ),
    "lesson_blocks": (
        f"{LEARNER} AND EXISTS (SELECT 1 FROM lessons l WHERE l.id = lesson_blocks.lesson_id)"
    ),
    "exercises": (
        f"{LEARNER} AND review_status = 'published' AND lesson_id IS NOT NULL "
        "AND EXISTS (SELECT 1 FROM lessons l WHERE l.id = exercises.lesson_id)"
    ),
    "documents": (
        f"{LEARNER} AND EXISTS (SELECT 1 FROM lesson_blocks b WHERE b.kind = 'document' "
        "AND b.body->>'document_id' = documents.id::text)"
    ),
}


def upgrade() -> None:
    for table, predicate in POLICIES.items():
        op.execute(f"CREATE POLICY learner_read ON {table} FOR SELECT USING ({predicate})")


def downgrade() -> None:
    for table in reversed(POLICIES):
        op.execute(f"DROP POLICY IF EXISTS learner_read ON {table}")

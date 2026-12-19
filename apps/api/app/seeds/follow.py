"""Demo Parcours 1 results (Phase 12): library courses assigned to two Horizon classes (the class
level and, as revision, the levels below), and a few weeks of exercises and lesson evaluations, so
the teachers' and the school's follow-up shows real figures. Amel is doing well, Inès is struggling
(low-score alert), Yanis has done nothing since he joined three weeks ago (inactivity alert).
Scores follow the same rules as the real backend (score = share of correct answers, pass
threshold read from the platform settings)."""

from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.core.ids import uuid7
from app.domain.leveling import CEFR_SCALE
from app.modules.content.models import (
    Course,
    CourseAssignment,
    Exercise,
    ExerciseUsage,
    Lesson,
    SchoolLibraryAccess,
)
from app.modules.identity.models import User
from app.modules.learning.models import (
    AssessmentAttempt,
    AttemptContext,
    AttemptStatus,
    ExerciseAttempt,
    LessonProgress,
    LessonStatus,
)
from app.modules.organization.models import ClassEnrollment, SchoolClass
from app.modules.platform.settings_store import load_pedagogy_settings

# Per learner: for each lesson (by position) a list of (days ago, share of correct answers).
# Practice answers are added in the days before each evaluation.
PROFILES: dict[str, dict[int, list[tuple[int, float]]]] = {
    "amel": {0: [(24, 0.8), (17, 1.0)], 1: [(9, 0.75), (3, 1.0)]},
    "ines": {0: [(20, 0.33), (12, 0.5)], 1: [(5, 0.5)]},
}


async def _assign(
    session: AsyncSession, cls: SchoolClass, by: User, platform: User
) -> list[Lesson]:
    """Assign the library courses of the class language up to its level (the class level first,
    then the lower ones as revision). Returns their lessons in that order."""
    levels = CEFR_SCALE[: CEFR_SCALE.index(cls.cefr_level) + 1]
    courses = (
        await session.scalars(
            select(Course).where(
                Course.school_id.is_(None),
                Course.language_code == cls.language_code,
                Course.cefr_level.in_(levels),
            )
        )
    ).all()
    lessons: list[Lesson] = []
    for course in sorted(courses, key=lambda c: -CEFR_SCALE.index(c.cefr_level)):
        # A library course reaches a school only once the platform grants it (§35).
        await session.execute(
            pg_insert(SchoolLibraryAccess)
            .values(course_id=course.id, school_id=cls.school_id, granted_by=platform.id)
            .on_conflict_do_nothing()
        )
        session.add(
            CourseAssignment(
                id=uuid7(),
                school_id=cls.school_id,
                course_id=course.id,
                class_id=cls.id,
                assigned_by=by.id,
            )
        )
        rows = await session.scalars(
            select(Lesson).where(Lesson.course_id == course.id).order_by(Lesson.position)
        )
        lessons.extend(rows.all())
    return lessons


def _outcomes(count: int, share: float) -> list[bool]:
    correct = round(count * share)
    return [i < correct for i in range(count)]


async def seed_follow(
    session: AsyncSession, classes: dict[str, SchoolClass], users: dict[str, User]
) -> int:
    """Returns the number of evaluations created."""
    threshold = (await load_pedagogy_settings(session)).lesson_pass_threshold
    now = utcnow()
    teacher = users["prof.anglais"]
    b1 = await _assign(session, classes["en-b1"], teacher, users["superadmin"])
    await _assign(session, classes["en-a2"], teacher, users["superadmin"])
    # Yanis joined the A2 class three weeks ago and has not started yet.
    await session.execute(
        update(ClassEnrollment)
        .where(
            ClassEnrollment.class_id == classes["en-a2"].id,
            ClassEnrollment.user_id == users["yanis"].id,
        )
        .values(enrolled_at=now - timedelta(days=21))
    )
    school_id = classes["en-b1"].school_id
    created = 0
    for key, plan in PROFILES.items():
        learner = users[key]
        for position, evaluations in plan.items():
            if position >= len(b1):
                continue
            lesson = b1[position]
            exercises = list(
                (
                    await session.scalars(
                        select(Exercise)
                        .where(Exercise.lesson_id == lesson.id)
                        .order_by(Exercise.position)
                    )
                ).all()
            )
            graded = [e for e in exercises if e.usage == ExerciseUsage.ASSESSMENT]
            practice = [e for e in exercises if e.usage == ExerciseUsage.PRACTICE]
            if not graded:
                continue
            best: float | None = None
            last: float | None = None
            validated_at = None
            for days, share in evaluations:
                at = now - timedelta(days=days, hours=2)
                for index, exercise in enumerate(practice):
                    ok = share >= 0.5 or index % 2 == 0
                    session.add(
                        ExerciseAttempt(
                            id=uuid7(),
                            user_id=learner.id,
                            exercise_id=exercise.id,
                            school_id=school_id,
                            context=AttemptContext.PRACTICE,
                            answer={},
                            is_correct=ok,
                            score=1.0 if ok else 0.0,
                            answered_at=at - timedelta(days=1, minutes=index),
                        )
                    )
                outcomes = _outcomes(len(graded), share)
                score = round(100 * sum(outcomes) / len(outcomes), 1)
                passed = score >= threshold
                attempt = AssessmentAttempt(
                    id=uuid7(),
                    user_id=learner.id,
                    lesson_id=lesson.id,
                    school_id=school_id,
                    status=AttemptStatus.SCORED,
                    exercise_ids=[str(e.id) for e in graded],
                    score=score,
                    pass_threshold=threshold,
                    passed=passed,
                    started_at=at - timedelta(minutes=12),
                    submitted_at=at,
                    scored_at=at,
                )
                session.add(attempt)
                await session.flush()
                for exercise, ok in zip(graded, outcomes, strict=True):
                    session.add(
                        ExerciseAttempt(
                            id=uuid7(),
                            user_id=learner.id,
                            exercise_id=exercise.id,
                            assessment_attempt_id=attempt.id,
                            school_id=school_id,
                            context=AttemptContext.ASSESSMENT,
                            answer={},
                            is_correct=ok,
                            score=1.0 if ok else 0.0,
                            answered_at=at,
                        )
                    )
                best = max(best or 0.0, score)
                last = score
                if passed and validated_at is None:
                    validated_at = at
                created += 1
            session.add(
                LessonProgress(
                    id=uuid7(),
                    user_id=learner.id,
                    lesson_id=lesson.id,
                    school_id=school_id,
                    status=LessonStatus.VALIDATED
                    if validated_at
                    else LessonStatus.NEEDS_REINFORCEMENT,
                    best_score=best,
                    last_score=last,
                    attempts=len(evaluations),
                    validated_at=validated_at,
                    updated_at=now - timedelta(days=evaluations[-1][0]),
                )
            )
    await session.flush()
    return created

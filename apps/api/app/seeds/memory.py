"""Demo memory history (Phase 9): an autonomous learner who already reviewed the notions of a
library lesson over the last two weeks, so that the "Réviser" page has something due today and
a memory curve. Events go through the real engine (append-only, replayed)."""

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.core.ids import uuid7
from app.domain.srs import ExerciseType, ReviewInput, ReviewSource, SelfRating
from app.modules.content.models import Course, Exercise, ExerciseNotion, Lesson, Notion
from app.modules.identity.models import User
from app.modules.memory import engine
from app.modules.memory.models import LearningPath, SourceType

# (days ago, rating) per notion front; the last review decides what is due today.
HISTORY = {
    "be going to": [(13, SelfRating.GOOD), (12, SelfRating.GOOD), (6, SelfRating.HARD)],
    "will (décision immédiate)": [(9, SelfRating.GOOD), (3, SelfRating.AGAIN)],
}


async def seed_memory(session: AsyncSession, learner: User, language: str, level: str) -> int:
    rows = await session.execute(
        select(Notion, Lesson)
        .join(ExerciseNotion, ExerciseNotion.notion_id == Notion.id)
        .join(Exercise, Exercise.id == ExerciseNotion.exercise_id)
        .join(Lesson, Lesson.id == Exercise.lesson_id)
        .join(Course, Course.id == Lesson.course_id)
        .where(Course.language_code == language, Course.cefr_level == level)
        .distinct()
    )
    config = await engine.srs_config(session)
    now = utcnow()
    count = 0
    for notion, lesson in rows.all():
        encounter = engine.Encounter(
            SourceType.LESSON, lesson.id, LearningPath.SCHOOL, None, lesson.title
        )
        row = await engine.meet(session, learner.id, notion, encounter)
        for days, rating in HISTORY.get(notion.front, []):
            review = ReviewInput(
                event_id=str(uuid7()),
                reviewed_at=now - timedelta(days=days),
                source=ReviewSource.FLASHCARD,
                exercise_type=ExerciseType.FLASHCARD,
                self_rating=rating,
            )
            await engine.record(session, row, review, config=config)
        count += 1
    return count

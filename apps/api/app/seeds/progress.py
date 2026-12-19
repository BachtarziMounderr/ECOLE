"""Demo data for Phase 11: three recent conversations scored well above 90 % at the learner's
level, so the real window rules (DEC-021) produce a pending "next level?" proposal."""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.core.ids import uuid7
from app.modules.communication.models import (
    Conversation,
    ConversationMessage,
    ConversationStatus,
    MessageRole,
    Situation,
)
from app.modules.identity.models import User
from app.modules.memory.models import LearningPath
from app.modules.progress import service as progress

# (situation slug, days ago, evaluated utterances, correct ones, learner lines)
HISTORY = (
    ("weekend-story", 6, 6, 6, "Last weekend I visited my cousins in Tlemcen."),
    ("daily-habits", 4, 5, 5, "I usually get up at seven and I walk to work."),
    ("introduce-yourself", 2, 7, 6, "I am a nurse and I work at the hospital in Oran."),
)


async def seed_level_proposal(session: AsyncSession, learner: User, language: str) -> bool:
    level = "A2"
    slugs = {
        s.slug: s
        for s in (
            await session.scalars(select(Situation).where(Situation.school_id.is_(None)))
        ).all()
    }
    now = utcnow()
    for slug, days, evaluated, correct, line in HISTORY:
        situation = slugs.get(slug)
        started = now - timedelta(days=days, minutes=20)
        conversation = Conversation(
            id=uuid7(),
            user_id=learner.id,
            language_code=language,
            situation_id=situation.id if situation else None,
            level_snapshot=level,
            target_notion_ids=[],
            target_usage={},
            status=ConversationStatus.COMPLETED,
            user_turns=evaluated,
            evaluated_utterances=evaluated,
            correct_utterances=correct,
            score=round(100 * correct / evaluated, 1),
            goal_reached=True,
            provider="mock",
            model="mock-1",
            prompt_version="v1",
            started_at=started,
            last_activity_at=started + timedelta(minutes=15),
            ended_at=started + timedelta(minutes=15),
            purge_after=date(started.year + 1, started.month, min(started.day, 28)),
        )
        session.add(conversation)
        await session.flush()
        for offset, (role, text) in enumerate(
            ((MessageRole.ASSISTANT, "Hello! Tell me about it."), (MessageRole.USER, line))
        ):
            session.add(
                ConversationMessage(
                    id=uuid7(),
                    conversation_id=conversation.id,
                    user_id=learner.id,
                    role=role,
                    client_id=uuid7() if role == MessageRole.USER else None,
                    content=text,
                    evaluable=True if role == MessageRole.USER else None,
                    wrote_in_target_language=True if role == MessageRole.USER else None,
                    created_at=started + timedelta(minutes=offset),
                )
            )
    await session.flush()
    return (
        await progress.evaluate(session, learner.id, language, LearningPath.COMMUNICATION)
        is not None
    )

"""Dynamic level adaptation (Phase 11, §21, DEC-012/021).

`evaluate` runs after each scored lesson assessment (Parcours 1) and each completed
conversation (Parcours 2). It only *proposes*; the personal level changes when the learner
accepts (REQ-LVL-006). The class level is never touched (REQ-LVL-008).
"""

import uuid
from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import Principal
from app.core.clock import utcnow
from app.core.errors import AppError, not_found
from app.core.ids import uuid7
from app.domain.conversation import counts_for_level
from app.domain.leveling import CEFR_SCALE, Direction, WindowRules, evaluate_window
from app.modules.communication.models import Conversation, ConversationStatus
from app.modules.content.models import Course, Lesson
from app.modules.learning.models import (
    AssessmentAttempt,
    AttemptStatus,
    LearnerLanguage,
    LevelSource,
)
from app.modules.memory.models import LearningPath
from app.modules.notifications.models import NotificationKind
from app.modules.notifications.service import notify
from app.modules.platform.settings_store import PedagogySettings, load_pedagogy_settings
from app.modules.progress.models import (
    LevelChange,
    LevelChangeReason,
    LevelProposal,
    ProposalOutcome,
    ProposalStatus,
)

# --- schemas ----------------------------------------------------------------------------------


class LevelProposalOut(BaseModel):
    id: uuid.UUID
    language_code: str
    path: LearningPath
    direction: Direction
    from_level: str
    to_level: str
    window_avg: float
    window_size: int
    created_at: datetime
    # For `reinforce_lower`: how long an accepted reinforcement lasts.
    reinforcement_days: int | None = None


class AcceptIn(BaseModel):
    # For `reinforce_lower` only: True lowers the personal level instead of reinforcing.
    lower_level_change: bool = False


class LevelStateOut(BaseModel):
    language_code: str
    level: str | None
    reinforcement_level: str | None
    reinforcement_until: datetime | None
    outcome: ProposalOutcome | None = None


class LevelChangeOut(BaseModel):
    from_level: str
    to_level: str
    reason: Literal["proposal_up", "proposal_down"]
    changed_at: datetime


# --- helpers ----------------------------------------------------------------------------------


def active_reinforcement(language: LearnerLanguage, now: datetime) -> str | None:
    """The lower level being reinforced (DEC-012), if any is still running."""
    if (
        language.reinforcement_level
        and language.reinforcement_until
        and language.reinforcement_until > now
    ):
        return language.reinforcement_level
    return None


def _rules(settings: PedagogySettings, path: LearningPath) -> WindowRules:
    size = (
        settings.level_window_lessons
        if path == LearningPath.SCHOOL
        else settings.level_window_conversations
    )
    return WindowRules(
        size=size,
        up_threshold=settings.level_up_threshold,
        down_threshold=settings.level_down_threshold,
        floor=settings.lesson_pass_threshold,
    )


async def _window_start(
    session: AsyncSession, user_id: uuid.UUID, lang: str, path: LearningPath
) -> datetime | None:
    """Only activities after the last decision count: a declined proposal is not made again
    before the window is entirely renewed (DEC-021), and a level change starts a new window."""
    decided = await session.scalar(
        select(func.max(LevelProposal.decided_at)).where(
            LevelProposal.user_id == user_id,
            LevelProposal.language_code == lang,
            LevelProposal.path == path,
        )
    )
    changed = await session.scalar(
        select(func.max(LevelChange.changed_at)).where(
            LevelChange.user_id == user_id, LevelChange.language_code == lang
        )
    )
    marks = [d for d in (decided, changed) if d is not None]
    return max(marks) if marks else None


async def _lesson_scores(
    session: AsyncSession,
    user_id: uuid.UUID,
    lang: str,
    level: str,
    since: datetime | None,
    limit: int,
) -> list[float]:
    """Parcours 1: the latest scored assessment of each lesson of the learner's level or
    above, most recent first. Lessons of a lower level do not count: retaking easy lessons
    must not fill a window towards "up" (security review, Phase 11)."""
    allowed = list(CEFR_SCALE[CEFR_SCALE.index(level) :]) if level in CEFR_SCALE else [level]
    latest = (
        select(
            AssessmentAttempt.lesson_id,
            AssessmentAttempt.score,
            AssessmentAttempt.submitted_at,
        )
        .join(Lesson, Lesson.id == AssessmentAttempt.lesson_id)
        .join(Course, Course.id == Lesson.course_id)
        .where(
            AssessmentAttempt.user_id == user_id,
            AssessmentAttempt.status == AttemptStatus.SCORED,
            AssessmentAttempt.score.is_not(None),
            AssessmentAttempt.submitted_at.is_not(None),
            Course.language_code == lang,
            Course.cefr_level.in_(allowed),
        )
        .order_by(AssessmentAttempt.lesson_id, AssessmentAttempt.submitted_at.desc())
        .ext(distinct_on(AssessmentAttempt.lesson_id))
    )
    if since is not None:
        latest = latest.where(AssessmentAttempt.submitted_at > since)
    sub = latest.subquery()
    rows = await session.execute(
        select(sub.c.score).order_by(sub.c.submitted_at.desc()).limit(limit)
    )
    return [float(s) for (s,) in rows.all()]


async def _conversation_scores(
    session: AsyncSession,
    user_id: uuid.UUID,
    lang: str,
    level: str,
    since: datetime | None,
    limit: int,
) -> list[float]:
    """Parcours 2: completed conversations at the current level with enough evaluated
    utterances (DEC-022), most recent first. Reinforcement conversations (lower level) do not
    count."""
    query = select(Conversation.score, Conversation.evaluated_utterances).where(
        Conversation.user_id == user_id,
        Conversation.language_code == lang,
        Conversation.status == ConversationStatus.COMPLETED,
        Conversation.level_snapshot == level,
        Conversation.score.is_not(None),
        Conversation.ended_at.is_not(None),
    )
    if since is not None:
        query = query.where(Conversation.ended_at > since)
    rows = await session.execute(query.order_by(Conversation.ended_at.desc()))
    scores = [float(s) for s, n in rows.all() if s is not None and counts_for_level(n)]
    return scores[:limit]


# --- evaluation -------------------------------------------------------------------------------


async def evaluate(
    session: AsyncSession, user_id: uuid.UUID, lang: str, path: LearningPath
) -> LevelProposal | None:
    """Called after a scored activity of `path`. Creates at most one pending proposal per
    learner, language and path."""
    language = await session.scalar(
        select(LearnerLanguage).where(
            LearnerLanguage.user_id == user_id,
            LearnerLanguage.language_code == lang,
            LearnerLanguage.archived_at.is_(None),
        )
    )
    if language is None or language.level is None:
        return None
    pending = await session.scalar(
        select(LevelProposal.id).where(
            LevelProposal.user_id == user_id,
            LevelProposal.language_code == lang,
            LevelProposal.path == path,
            LevelProposal.status == ProposalStatus.PENDING,
        )
    )
    if pending is not None:
        return None
    settings = await load_pedagogy_settings(session)
    rules = _rules(settings, path)
    since = await _window_start(session, user_id, lang, path)
    if path == LearningPath.SCHOOL:
        scores = await _lesson_scores(session, user_id, lang, language.level, since, rules.size)
    else:
        scores = await _conversation_scores(
            session, user_id, lang, language.level, since, rules.size
        )
    draft = evaluate_window(scores, language.level, rules)
    if draft is None:
        return None
    # ON CONFLICT: two concurrent submissions completing the window must not fail (and roll
    # back the learner's assessment) on the one-pending index (security review, Phase 11).
    new_id = await session.scalar(
        pg_insert(LevelProposal)
        .values(
            id=uuid7(),
            user_id=user_id,
            language_code=lang,
            path=path,
            direction=draft.direction,
            from_level=draft.from_level,
            to_level=draft.to_level,
            window_avg=draft.window_avg,
            window_size=rules.size,
            status=ProposalStatus.PENDING,
            created_at=utcnow(),
        )
        .on_conflict_do_nothing(
            index_elements=["user_id", "language_code", "path"],
            index_where=text("status = 'pending'"),
        )
        .returning(LevelProposal.id)
    )
    if new_id is None:
        return None
    await notify(
        session,
        user_id,
        NotificationKind.LEVEL_PROPOSAL,
        "Un ajustement de niveau vous est proposé",
        "Vos derniers résultats suggèrent un changement de niveau : à vous de décider.",
        url=f"/app/progress?lang={lang}",
    )
    return await session.get(LevelProposal, new_id)


# --- learner actions --------------------------------------------------------------------------


def _out(p: LevelProposal, reinforcement_days: int) -> LevelProposalOut:
    return LevelProposalOut(
        id=p.id,
        language_code=p.language_code,
        path=p.path,
        direction=p.direction,
        from_level=p.from_level,
        to_level=p.to_level,
        window_avg=p.window_avg,
        window_size=p.window_size,
        created_at=p.created_at,
        reinforcement_days=(
            reinforcement_days if p.direction == Direction.REINFORCE_LOWER else None
        ),
    )


async def _languages(session: AsyncSession, user_id: uuid.UUID) -> dict[str, LearnerLanguage]:
    rows = await session.scalars(
        select(LearnerLanguage)
        .where(LearnerLanguage.user_id == user_id, LearnerLanguage.archived_at.is_(None))
        .execution_options(populate_existing=True)
    )
    return {row.language_code: row for row in rows.all()}


def _stale(p: LevelProposal, languages: dict[str, LearnerLanguage]) -> bool:
    """The level changed since the proposal was made (other path, placement test), or the
    language was archived."""
    language = languages.get(p.language_code)
    return language is None or language.level != p.from_level


async def pending(session: AsyncSession, principal: Principal) -> list[LevelProposalOut]:
    rows = (
        await session.scalars(
            select(LevelProposal)
            .where(
                LevelProposal.user_id == principal.user_id,
                LevelProposal.status == ProposalStatus.PENDING,
            )
            .order_by(LevelProposal.created_at)
        )
    ).all()
    languages = await _languages(session, principal.user_id)
    days = (await load_pedagogy_settings(session)).level_reinforcement_days
    now = utcnow()
    out = []
    for p in rows:
        if _stale(p, languages):
            p.status = ProposalStatus.EXPIRED
            p.decided_at = now
            continue
        out.append(_out(p, days))
    await session.flush()
    return out


async def _pending_proposal(
    session: AsyncSession, principal: Principal, proposal_id: uuid.UUID
) -> LevelProposal:
    proposal = await session.scalar(
        select(LevelProposal)
        .where(LevelProposal.id == proposal_id, LevelProposal.user_id == principal.user_id)
        .with_for_update()
    )
    if proposal is None:
        raise not_found()
    if proposal.status != ProposalStatus.PENDING:
        raise AppError(409, "not_pending", "Cette proposition a déjà été traitée.")
    return proposal


async def _expire_others(session: AsyncSession, proposal: LevelProposal, now: datetime) -> None:
    """The level changed: the other path's open proposal no longer applies."""
    await session.execute(
        update(LevelProposal)
        .where(
            LevelProposal.user_id == proposal.user_id,
            LevelProposal.language_code == proposal.language_code,
            LevelProposal.status == ProposalStatus.PENDING,
            LevelProposal.id != proposal.id,
        )
        .values(status=ProposalStatus.EXPIRED, decided_at=now)
    )


async def accept(
    session: AsyncSession, principal: Principal, proposal_id: uuid.UUID, body: AcceptIn
) -> LevelStateOut:
    # Lock order: the learner's language row, then the proposal. Two concurrent accepts (one
    # per path) serialise instead of deadlocking or losing an update.
    owned = await session.scalar(
        select(LevelProposal.language_code).where(
            LevelProposal.id == proposal_id, LevelProposal.user_id == principal.user_id
        )
    )
    if owned is None:
        raise not_found()
    await session.execute(
        select(LearnerLanguage.id)
        .where(LearnerLanguage.user_id == principal.user_id, LearnerLanguage.language_code == owned)
        .with_for_update()
    )
    proposal = await _pending_proposal(session, principal, proposal_id)
    languages = await _languages(session, principal.user_id)
    now = utcnow()
    if _stale(proposal, languages):
        proposal.status = ProposalStatus.EXPIRED
        proposal.decided_at = now
        await session.flush()
        raise AppError(
            409,
            "not_pending",
            "Ton niveau a changé depuis cette proposition : elle n'est plus valable.",
        )
    language = languages[proposal.language_code]
    proposal.status = ProposalStatus.ACCEPTED
    proposal.decided_at = now
    change_level = proposal.direction == Direction.UP or body.lower_level_change
    if change_level:
        proposal.outcome = (
            ProposalOutcome.LEVEL_UP
            if proposal.direction == Direction.UP
            else ProposalOutcome.LEVEL_DOWN
        )
        session.add(
            LevelChange(
                id=uuid7(),
                user_id=principal.user_id,
                language_code=language.language_code,
                from_level=proposal.from_level,
                to_level=proposal.to_level,
                reason=(
                    LevelChangeReason.PROPOSAL_UP
                    if proposal.direction == Direction.UP
                    else LevelChangeReason.PROPOSAL_DOWN
                ),
                proposal_id=proposal.id,
                changed_at=now,
            )
        )
        language.level = proposal.to_level
        language.level_source = LevelSource.LEVEL_CHANGE
        language.reinforcement_level = None
        language.reinforcement_until = None
        await _expire_others(session, proposal, now)
    else:
        # DEC-012: targeted reinforcement of the lower level, the level itself is unchanged.
        settings = await load_pedagogy_settings(session)
        proposal.outcome = ProposalOutcome.REINFORCEMENT
        language.reinforcement_level = proposal.to_level
        language.reinforcement_until = now + timedelta(days=settings.level_reinforcement_days)
    await session.flush()
    return _state(language, proposal.outcome)


async def decline(session: AsyncSession, principal: Principal, proposal_id: uuid.UUID) -> None:
    proposal = await _pending_proposal(session, principal, proposal_id)
    proposal.status = ProposalStatus.DECLINED
    proposal.decided_at = utcnow()
    await session.flush()


def _state(language: LearnerLanguage, outcome: ProposalOutcome | None = None) -> LevelStateOut:
    return LevelStateOut(
        language_code=language.language_code,
        level=language.level,
        reinforcement_level=active_reinforcement(language, utcnow()),
        reinforcement_until=(
            language.reinforcement_until if active_reinforcement(language, utcnow()) else None
        ),
        outcome=outcome,
    )


async def _own_language(session: AsyncSession, principal: Principal, lang: str) -> LearnerLanguage:
    language = (await _languages(session, principal.user_id)).get(lang)
    if language is None:
        raise not_found()
    return language


async def level_state(session: AsyncSession, principal: Principal, lang: str) -> LevelStateOut:
    return _state(await _own_language(session, principal, lang))


async def stop_reinforcement(session: AsyncSession, principal: Principal, lang: str) -> None:
    language = await _own_language(session, principal, lang)
    language.reinforcement_level = None
    language.reinforcement_until = None
    await session.flush()


async def level_history(
    session: AsyncSession, principal: Principal, lang: str
) -> list[LevelChangeOut]:
    await _own_language(session, principal, lang)
    rows = await session.scalars(
        select(LevelChange)
        .where(LevelChange.user_id == principal.user_id, LevelChange.language_code == lang)
        .order_by(LevelChange.changed_at.desc())
    )
    return [
        LevelChangeOut(
            from_level=r.from_level,
            to_level=r.to_level,
            reason=r.reason.value,
            changed_at=r.changed_at,
        )
        for r in rows.all()
    ]

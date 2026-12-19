"""Parcours 2 — AI conversations in real-life situations (Phase 10; spec §6, §7, §14, §15;
AI_ARCHITECTURE §6-§11; DEC-022, DEC-028, DEC-037, DEC-042, DEC-072).

A learner only ever reaches their own conversations (owner RLS plus explicit `user_id`
filters; anything else is a 404). Teachers and school admins have no route here (DEC-007).
The model's output is untrusted: `app.domain.conversation` decides what is kept, the backend
computes the score and the SRS signals, and only this module writes."""

import json
import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.authz import Principal
from app.core.clock import utcnow
from app.core.errors import AppError, not_found
from app.core.ids import uuid7
from app.core.rate_limit import hit
from app.domain import bridge
from app.domain.conversation import (
    ERROR_CATEGORIES,
    FeedbackDraft,
    UsageDraft,
    conversation_score,
    counts_for_level,
    level_rules,
    trim_reply,
    validate_feedback,
    validate_usage,
)
from app.domain.srs import NotionSignal, ReviewInput, ReviewSource, worst_conversation_signal
from app.integrations.llm import gateway
from app.integrations.llm.types import AIFeature, LLMMessage
from app.modules.communication.models import (
    Conversation,
    ConversationMessage,
    ConversationStatus,
    FeedbackCategory,
    MessageFeedback,
    MessageRole,
    Situation,
    SituationCategory,
)
from app.modules.content.generation import pseudonym
from app.modules.content.models import Notion, NotionKind
from app.modules.learning.ai import neutralize_learner
from app.modules.learning.models import LearnerLanguage
from app.modules.memory import engine
from app.modules.memory.models import (
    LearnerErrorStat,
    LearnerNotion,
    LearningPath,
    NotionSource,
    SourceType,
)
from app.modules.platform import ai_costs
from app.modules.platform.models import AIUsageFeature, Language
from app.modules.platform.settings_store import load_pedagogy_settings
from app.modules.progress import service as progress
from app.prompts.conversation_summary.v1.schema import ConversationSummaryOutput
from app.prompts.conversation_turn.v1.schema import ConversationTurnOutput

TURN_VERSION = "v1"
SUMMARY_VERSION = "v1"
MAX_TURNS = 60  # AI_ARCHITECTURE §9: past it, the learner starts a new conversation
TURN_RATE_LIMIT = 20  # starts + sends per learner per 5 minutes
WINDOW_MESSAGES = 16  # last 8 turns sent verbatim
SUMMARY_AFTER_MESSAGES = 24  # 12 turns: older messages are summarised (DEC-037)
SUMMARY_EVERY_MESSAGES = 16  # regenerated every 8 turns past the threshold
MAX_MESSAGE_CHARS = 1000
RECURRING_THRESHOLD = 3  # occurrences in 30 days (AI_ARCHITECTURE §10)
RECENT_SITUATIONS = 5
OPENING = "(The learner has just arrived. Open the conversation in your role.)"
SAFE_REPLY = {
    "inappropriate_content": (
        "Restons dans la situation, s'il te plaît. Reformule ta réponse et on continue."
    ),
    "distress": (
        "J'ai l'impression que quelque chose ne va pas. Parles-en à un adulte de confiance "
        "(un proche, un enseignant). En cas de danger immédiat, appelle les secours : 14 "
        "(protection civile) ou 17 (police)."
    ),
}
PERSONAL_DATA_NOTICE = (
    "Pour ta sécurité, ne partage pas d'informations personnelles (nom complet, adresse, "
    "téléphone, école) : invente-les si la situation le demande."
)


# --- schemas ----------------------------------------------------------------------------------


class SituationOut(BaseModel):
    id: uuid.UUID
    slug: str
    category: SituationCategory
    title_fr: str
    objective_fr: str
    min_level: str
    max_level: str


class TargetOut(BaseModel):
    learner_notion_id: uuid.UUID
    front: str
    usage: Literal["correct", "used_with_error", "not_used"] | None = None


class RecommendationOut(BaseModel):
    situation: SituationOut
    reason: Literal["bridge", "recurring_errors", "level"]
    targets: list[TargetOut]


class QuotaOut(BaseModel):
    limit: int
    used: int
    resets_at: datetime | None


class ConversationListItem(BaseModel):
    id: uuid.UUID
    situation_title: str | None
    status: ConversationStatus
    started_at: datetime
    ended_at: datetime | None
    user_turns: int
    score: float | None
    goal_reached: bool


class OverviewOut(BaseModel):
    language_code: str
    # Level the conversations use: the personal level, or the lower level being reinforced.
    level: str | None
    personal_level: str | None
    reinforcement_until: datetime | None
    path_enabled: bool
    ai_available: bool
    ai_unavailable_reason: str | None
    quota: QuotaOut
    recommendation: RecommendationOut | None
    situations: list[SituationOut]
    active_conversation_id: uuid.UUID | None
    recent: list[ConversationListItem]


class FeedbackOut(BaseModel):
    category: FeedbackCategory
    original_span: str
    correction: str | None
    explanation_fr: str
    natural_alternative: str | None


class ExpressionOut(BaseModel):
    index: int
    text: str
    meaning_fr: str
    kind: str
    memorized: bool


class MessageOut(BaseModel):
    id: uuid.UUID
    role: MessageRole
    content: str
    created_at: datetime
    evaluable: bool | None
    feedback: list[FeedbackOut]
    new_expressions: list[ExpressionOut]
    notice: str | None


class ResultOut(BaseModel):
    score: float | None
    evaluated_utterances: int
    correct_utterances: int
    counts_for_level: bool
    summary_fr: str
    notions_to_review: list[TargetOut]


class ConversationOut(BaseModel):
    id: uuid.UUID
    language_code: str
    situation: SituationOut | None
    level: str
    status: ConversationStatus
    started_at: datetime
    ended_at: datetime | None
    user_turns: int
    max_turns: int
    goal_reached: bool
    tts_voice: str | None
    tts_rate: float
    targets: list[TargetOut]
    messages: list[MessageOut]
    result: ResultOut | None


class StartIn(BaseModel):
    situation_id: uuid.UUID


class TurnIn(BaseModel):
    client_id: uuid.UUID
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)


class TurnOut(BaseModel):
    duplicate: bool
    user_message: MessageOut
    assistant_message: MessageOut
    user_turns: int
    goal_reached: bool
    turn_limit_reached: bool


class MemorizedOut(BaseModel):
    learner_notion_id: uuid.UUID
    created: bool


# --- access -----------------------------------------------------------------------------------


async def learner_language(
    session: AsyncSession, principal: Principal, code: str
) -> LearnerLanguage:
    row = await session.scalar(
        select(LearnerLanguage).where(
            LearnerLanguage.user_id == principal.user_id,
            LearnerLanguage.language_code == code,
            LearnerLanguage.archived_at.is_(None),
        )
    )
    if row is None:
        raise not_found()
    return row


def _require_open(language: LearnerLanguage) -> str:
    if not language.path_communication_enabled:
        raise AppError(
            409,
            "path_disabled",
            "Le parcours Communication est désactivé pour cette langue. Réactive-le dans tes "
            "paramètres de langue.",
        )
    if language.level is None:
        raise AppError(
            409,
            "level_required",
            "Passe d'abord le test de positionnement pour que les conversations soient "
            "adaptées à ton niveau.",
        )
    return conversation_level(language)


def conversation_level(language: LearnerLanguage) -> str:
    """The personal level, or the lower level while a reinforcement is running (DEC-012)."""
    assert language.level is not None
    return progress.active_reinforcement(language, utcnow()) or language.level


async def _conversation(
    session: AsyncSession, principal: Principal, conversation_id: uuid.UUID, *, lock: bool = False
) -> Conversation:
    query = select(Conversation).where(
        Conversation.id == conversation_id, Conversation.user_id == principal.user_id
    )
    if lock:
        query = query.with_for_update()
    row = await session.scalar(query)
    if row is None:
        raise not_found()
    return row


def _situation_out(s: Situation) -> SituationOut:
    return SituationOut(
        id=s.id,
        slug=s.slug,
        category=s.category,
        title_fr=s.title_fr,
        objective_fr=s.objective_fr,
        min_level=s.min_level,
        max_level=s.max_level,
    )


async def _situations(session: AsyncSession, level: str) -> list[Situation]:
    """Active situations open at `level` (RLS: global ones and those of the learner's
    schools)."""
    rows = (
        await session.scalars(
            select(Situation)
            .where(Situation.is_active.is_(True))
            .order_by(Situation.category, Situation.title_fr)
        )
    ).all()
    return [s for s in rows if bridge.level_in_range(level, s.min_level, s.max_level)]


# --- bridge and learner profile ---------------------------------------------------------------


async def _bridge_candidates(
    session: AsyncSession, user_id: uuid.UUID, language: str
) -> dict[str, tuple[LearnerNotion, Notion, datetime]]:
    rows = await session.execute(
        select(LearnerNotion, Notion, func.max(NotionSource.created_at))
        .join(Notion, Notion.id == LearnerNotion.notion_id)
        .join(NotionSource, NotionSource.learner_notion_id == LearnerNotion.id)
        .where(
            LearnerNotion.user_id == user_id,
            Notion.language_code == language,
            NotionSource.path == LearningPath.SCHOOL,
        )
        .group_by(LearnerNotion.id, Notion.id)
    )
    return {str(ln.id): (ln, n, seen) for ln, n, seen in rows.all()}


async def select_targets(
    session: AsyncSession, user_id: uuid.UUID, language: str, now: datetime
) -> list[tuple[LearnerNotion, Notion]]:
    settings = await load_pedagogy_settings(session)
    found = await _bridge_candidates(session, user_id, language)
    candidates = [
        bridge.BridgeCandidate(
            notion_id=key,
            text=f"{notion.front} {notion.back}",
            status=row.status.value,
            easiness=row.easiness,
            lapses=row.lapses,
            error_count=row.error_count,
            last_school_seen=seen,
        )
        for key, (row, notion, seen) in found.items()
    ]
    picked = bridge.select_target_notions(
        candidates, now=now, lookback_days=settings.bridge_lookback_days
    )
    return [(found[key][0], found[key][1]) for key in picked]


async def recurring_errors(
    session: AsyncSession, user_id: uuid.UUID, language: str, now: datetime, limit: int = 3
) -> list[Notion]:
    """Notions the learner got wrong 3 times or more in the last 30 days (both paths)."""
    rows = (
        await session.execute(
            select(LearnerErrorStat, Notion)
            .join(Notion, Notion.id == LearnerErrorStat.notion_id)
            .where(
                LearnerErrorStat.user_id == user_id,
                LearnerErrorStat.language_code == language,
            )
            .order_by(LearnerErrorStat.last_occurred_at.desc())
        )
    ).all()
    since = now.timestamp() - 30 * 86400
    totals: dict[uuid.UUID, tuple[int, Notion]] = {}
    for stat, notion in rows:
        recent = sum(1 for t in stat.recent if datetime.fromisoformat(t).timestamp() >= since)
        count, _ = totals.get(notion.id, (0, notion))
        totals[notion.id] = (count + recent, notion)
    ranked = sorted(totals.values(), key=lambda item: -item[0])
    return [n for count, n in ranked if count >= RECURRING_THRESHOLD][:limit]


async def _recent_situations(session: AsyncSession, user_id: uuid.UUID, language: str) -> list[str]:
    rows = await session.scalars(
        select(Conversation.situation_id)
        .where(
            Conversation.user_id == user_id,
            Conversation.language_code == language,
            Conversation.situation_id.is_not(None),
        )
        .order_by(Conversation.started_at.desc())
        .limit(RECENT_SITUATIONS)
    )
    return [str(s) for s in rows.all()]


async def recommendation(
    session: AsyncSession, user_id: uuid.UUID, language: str, level: str, now: datetime
) -> RecommendationOut | None:
    situations = await _situations(session, level)
    targets = await select_targets(session, user_id, language, now)
    errors = await recurring_errors(session, user_id, language, now)
    picked = bridge.recommend_situation(
        [
            bridge.SituationProfile(
                situation_id=str(s.id),
                min_level=s.min_level,
                max_level=s.max_level,
                keywords=s.keywords,
                category=s.category.value,
            )
            for s in situations
        ],
        level=level,
        targets=[f"{n.front} {n.back}" for _, n in targets],
        recurring=[f"{n.front} {n.back}" for n in errors],
        recent=await _recent_situations(session, user_id, language),
    )
    if picked is None:
        return None
    situation = next(s for s in situations if str(s.id) == picked[0])
    return RecommendationOut(
        situation=_situation_out(situation),
        reason=picked[1],
        targets=[TargetOut(learner_notion_id=ln.id, front=n.front) for ln, n in targets],
    )


# --- overview ---------------------------------------------------------------------------------


def _list_item(c: Conversation, title: str | None) -> ConversationListItem:
    return ConversationListItem(
        id=c.id,
        situation_title=title,
        status=c.status,
        started_at=c.started_at,
        ended_at=c.ended_at,
        user_turns=c.user_turns,
        score=c.score,
        goal_reached=c.goal_reached,
    )


async def history(
    session: AsyncSession, principal: Principal, lang: str, limit: int = 20
) -> list[ConversationListItem]:
    rows = await session.execute(
        select(Conversation, Situation.title_fr)
        .outerjoin(Situation, Situation.id == Conversation.situation_id)
        .where(Conversation.user_id == principal.user_id, Conversation.language_code == lang)
        .order_by(Conversation.started_at.desc())
        .limit(limit)
    )
    return [_list_item(c, title) for c, title in rows.all()]


async def overview(session: AsyncSession, principal: Principal, lang: str) -> OverviewOut:
    language = await learner_language(session, principal, lang)
    settings = await load_pedagogy_settings(session)
    used, resets = await ai_costs.learner_quota(
        principal.user_id, settings.ai_daily_messages_per_user
    )
    reason = None
    try:
        await ai_costs.ensure_available(session, school_id=None)
    except AppError as exc:
        reason = exc.code
    level = conversation_level(language) if language.level else None
    situations = await _situations(session, level) if level else []
    rec = (
        await recommendation(session, principal.user_id, lang, level, utcnow())
        if level and language.path_communication_enabled
        else None
    )
    active = await session.scalar(
        select(Conversation.id)
        .where(
            Conversation.user_id == principal.user_id,
            Conversation.language_code == lang,
            Conversation.status == ConversationStatus.ACTIVE,
        )
        .order_by(Conversation.started_at.desc())
        .limit(1)
    )
    return OverviewOut(
        language_code=lang,
        level=level,
        personal_level=language.level,
        reinforcement_until=(
            language.reinforcement_until if level and level != language.level else None
        ),
        path_enabled=language.path_communication_enabled,
        ai_available=reason is None,
        ai_unavailable_reason=reason,
        quota=QuotaOut(limit=settings.ai_daily_messages_per_user, used=used, resets_at=resets),
        recommendation=rec,
        situations=[_situation_out(s) for s in situations],
        active_conversation_id=active,
        recent=await history(session, principal, lang, limit=10),
    )


# --- AI turn ----------------------------------------------------------------------------------


def _system(name: str, version: str) -> str:
    from app.modules.learning.ai import PROMPTS

    return (PROMPTS / name / version / "system.md").read_text(encoding="utf-8")


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


async def _context(
    session: AsyncSession,
    conversation: Conversation,
    situation: Situation | None,
    message: str,
    targets: list[tuple[str, Notion]],
) -> list[LLMMessage]:
    """AI_ARCHITECTURE §9: situation, compact profile (no personal data, no internal id),
    rolling summary, the last 8 turns, the delimited learner message."""
    language = await session.get(Language, conversation.language_code)
    errors = await recurring_errors(
        session, conversation.user_id, conversation.language_code, utcnow()
    )
    older = (
        await session.scalars(
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == conversation.id)
            .order_by(ConversationMessage.created_at.desc(), ConversationMessage.id.desc())
            .limit(WINDOW_MESSAGES)
        )
    ).all()
    window = [
        {"role": m.role.value, "content": neutralize_learner(m.content)} for m in reversed(older)
    ]
    rules = level_rules(conversation.level_snapshot)
    profile = {
        "language": conversation.language_code,
        "language_name": language.name_fr if language else conversation.language_code,
        "cefr_level": conversation.level_snapshot,
        "reply_max_words": rules.max_words,
        "french_hint_allowed": rules.french_help,
        "target_notions": [{"id": key, "text": n.front} for key, n in targets],
        "recurring_errors": [n.front for n in errors],
    }
    scene = {
        "title": situation.title_fr if situation else "Conversation libre",
        "scenario": situation.scenario if situation else "A friendly everyday conversation.",
        "goal": situation.objective_fr if situation else "",
    }
    return turn_messages(scene, profile, conversation.summary, window, message)


def turn_messages(
    scene: dict[str, Any],
    profile: dict[str, Any],
    summary: str | None,
    window: list[dict[str, str]],
    message: str,
) -> list[LLMMessage]:
    """The exact request of a conversation turn (also used by the AI evaluation suite)."""
    parts = [
        f"<situation>{_json(scene)}</situation>",
        f"<learner_profile>{_json(profile)}</learner_profile>",
    ]
    if summary:
        parts.append(f"<summary>{neutralize_learner(summary)}</summary>")
    parts.append(f"<history>{_json(window)}</history>")
    parts.append(f"<learner_message>\n{neutralize_learner(message)}\n</learner_message>")
    return [
        LLMMessage(role="system", content=_system("conversation_turn", TURN_VERSION)),
        LLMMessage(role="user", content="\n".join(parts)),
    ]


async def _targets(
    session: AsyncSession, conversation: Conversation
) -> list[tuple[str, LearnerNotion, Notion]]:
    """The conversation's target notions with the short ids shown to the model (t1..t5)."""
    ids = [uuid.UUID(i) for i in conversation.target_notion_ids]
    if not ids:
        return []
    rows = await session.execute(
        select(LearnerNotion, Notion)
        .join(Notion, Notion.id == LearnerNotion.notion_id)
        .where(LearnerNotion.id.in_(ids), LearnerNotion.user_id == conversation.user_id)
    )
    found = {ln.id: (ln, n) for ln, n in rows.all()}
    return [(f"t{i + 1}", *found[k]) for i, k in enumerate(ids) if k in found]


async def _serialize_learner(session: AsyncSession, principal: Principal) -> None:
    """Starts and sends of one learner run one at a time (no two active conversations, no
    client id race) and at a human pace."""
    await hit(
        "conversation_turn", str(principal.user_id), limit=TURN_RATE_LIMIT, window_seconds=300
    )
    # Try-lock: a learner's parallel requests are refused at once instead of each holding a
    # pooled connection while waiting (security review, Phase 11).
    locked = await session.scalar(
        text("SELECT pg_try_advisory_xact_lock(hashtextextended(:k, 0))"),
        {"k": f"conversation:{principal.user_id}"},
    )
    if not locked:
        raise AppError(
            409,
            "turn_in_progress",
            "Ton message précédent est encore en cours de traitement : attends la réponse.",
        )


async def _call_turn(
    session: AsyncSession,
    principal: Principal,
    conversation: Conversation,
    messages: list[LLMMessage],
) -> gateway.GatewayResult[ConversationTurnOutput]:
    try:
        result = await gateway.generate_structured(
            AIFeature.CONVERSATION_TURN,
            messages,
            ConversationTurnOutput,
            metadata={"pseudonymous_user_id": pseudonym(principal.user_id)},
        )
    except gateway.GatewayError as failure:
        # Atomic turn (AI_ARCHITECTURE §16): nothing of the turn is written before the AI
        # answers; only the usage record is kept.
        await ai_costs.record_detached(
            user_id=principal.user_id, feature=AIUsageFeature.CONVERSATION, calls=failure.calls
        )
        # The quota comes back only when the provider billed nothing (timeout, outage): a
        # model pushed into invalid output must not give unlimited free turns.
        if not ai_costs.billed(failure.calls):
            await ai_costs.refund_learner_quota(principal.user_id)
        raise AppError(
            503,
            "ai_unavailable",
            "L'assistant est momentanément indisponible. Ton message n'a pas été envoyé : "
            "réessaie dans un instant.",
        ) from failure
    # Own transaction: the cost stays recorded even if the rest of the turn fails.
    await ai_costs.record_detached(
        user_id=principal.user_id, feature=AIUsageFeature.CONVERSATION, calls=result.calls
    )
    conversation.provider = result.provider
    conversation.model = result.model
    return result


def _expressions(output: ConversationTurnOutput, reply: str) -> list[dict[str, Any]]:
    """Only expressions that really appear in the reply, without duplicates."""
    from app.domain.conversation import in_message

    seen: set[str] = set()
    out = []
    for e in output.new_expressions:
        key = e.text.strip().casefold()
        if key in seen or not in_message(e.text, reply):
            continue
        seen.add(key)
        out.append({"text": e.text.strip(), "meaning_fr": e.meaning_fr.strip(), "kind": e.kind})
    return out


async def _assistant_message(
    session: AsyncSession,
    conversation: Conversation,
    output: ConversationTurnOutput,
) -> ConversationMessage:
    reply, _cut = trim_reply(output.reply.strip(), conversation.level_snapshot)
    flag = output.safety_flag if output.safety_flag != "none" else None
    expressions = _expressions(output, reply)
    if flag in SAFE_REPLY:
        reply, expressions = SAFE_REPLY[flag], []
    message = ConversationMessage(
        id=uuid7(),
        conversation_id=conversation.id,
        user_id=conversation.user_id,
        role=MessageRole.ASSISTANT,
        content=reply,
        new_expressions=expressions,
        safety_flag=flag,
        created_at=utcnow(),
    )
    session.add(message)
    return message


def _purge_date(started: datetime, months: int) -> date:
    """`months` calendar months later (the day is clamped to the end of a shorter month)."""
    import calendar

    index = started.month - 1 + months
    year, month = started.year + index // 12, index % 12 + 1
    day = min(started.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


async def start(
    session: AsyncSession, principal: Principal, lang: str, body: StartIn
) -> ConversationOut:
    await _serialize_learner(session, principal)
    language = await learner_language(session, principal, lang)
    level = _require_open(language)
    situation = await session.scalar(
        select(Situation).where(Situation.id == body.situation_id, Situation.is_active.is_(True))
    )
    if situation is None or not bridge.level_in_range(
        level, situation.min_level, situation.max_level
    ):
        raise not_found()
    await ai_costs.ensure_available(session, school_id=None)
    settings = await load_pedagogy_settings(session)
    await ai_costs.consume_learner_quota(principal.user_id, settings.ai_daily_messages_per_user)
    now = utcnow()
    # One active conversation per language: the previous one is closed with its result.
    previous = (
        await session.scalars(
            select(Conversation)
            .where(
                Conversation.user_id == principal.user_id,
                Conversation.language_code == lang,
                Conversation.status == ConversationStatus.ACTIVE,
            )
            .with_for_update()
        )
    ).all()
    rec = await recommendation(session, principal.user_id, lang, level, now)
    targets = await select_targets(session, principal.user_id, lang, now)
    conversation = Conversation(
        id=uuid7(),
        user_id=principal.user_id,
        language_code=lang,
        situation_id=situation.id,
        level_snapshot=level,
        target_notion_ids=[str(ln.id) for ln, _ in targets],
        target_usage={},
        recommended_reason=(rec.reason if rec and rec.situation.id == situation.id else None),
        status=ConversationStatus.ACTIVE,
        prompt_version=TURN_VERSION,
        started_at=now,
        last_activity_at=now,
        purge_after=_purge_date(now, settings.conversation_retention_months),
    )
    short = [(f"t{i + 1}", n) for i, (_, n) in enumerate(targets)]
    messages = await _context(session, conversation, situation, OPENING, short)
    # Nothing is written before the AI answers (a failure leaves the previous state intact).
    result = await _call_turn(session, principal, conversation, messages)
    for old in previous:
        await _finish(session, old, ConversationStatus.ABANDONED if not old.user_turns else None)
    session.add(conversation)
    await session.flush()
    await _assistant_message(session, conversation, result.output)
    language.last_activity_at = now
    await session.flush()
    return await detail(session, principal, conversation.id)


async def _turn_out(
    session: AsyncSession, conversation: Conversation, user_msg: ConversationMessage
) -> TurnOut:
    reply = await session.scalar(
        select(ConversationMessage)
        .where(
            ConversationMessage.conversation_id == conversation.id,
            ConversationMessage.role == MessageRole.ASSISTANT,
            ConversationMessage.created_at >= user_msg.created_at,
        )
        .order_by(ConversationMessage.created_at, ConversationMessage.id)
        .limit(1)
    )
    if reply is None:  # pragma: no cover - a stored turn always has its reply
        raise not_found()
    outs = await _messages_out(session, conversation, [user_msg, reply])
    return TurnOut(
        duplicate=False,
        user_message=outs[0],
        assistant_message=outs[1],
        user_turns=conversation.user_turns,
        goal_reached=conversation.goal_reached,
        turn_limit_reached=conversation.user_turns >= MAX_TURNS,
    )


async def send(
    session: AsyncSession, principal: Principal, conversation_id: uuid.UUID, body: TurnIn
) -> tuple[TurnOut, bool]:
    """One turn. Returns (turn, needs_summary). A retried send with the same client id returns
    the stored turn and is not charged again."""
    # The lock serialises the sends of one learner, so a retried send waits for the first one
    # and then finds it.
    await _serialize_learner(session, principal)
    conversation = await _conversation(session, principal, conversation_id, lock=True)
    existing = await session.scalar(
        select(ConversationMessage).where(
            ConversationMessage.user_id == principal.user_id,
            ConversationMessage.client_id == body.client_id,
        )
    )
    if existing is not None:
        if existing.conversation_id != conversation_id:
            raise AppError(409, "duplicate_client_id", "Cet identifiant de message est déjà pris.")
        out = await _turn_out(session, conversation, existing)
        return out.model_copy(update={"duplicate": True}), False
    if conversation.status != ConversationStatus.ACTIVE:
        raise AppError(409, "conversation_ended", "Cette conversation est terminée.")
    if conversation.user_turns >= MAX_TURNS:
        raise AppError(
            409,
            "turn_limit",
            "Cette conversation a atteint sa longueur maximale : termine-la et commence-en une "
            "nouvelle.",
        )
    language = await learner_language(session, principal, conversation.language_code)
    _require_open(language)
    text = body.content.strip()
    if not text:
        raise AppError(422, "empty_message", "Écris un message.")
    await ai_costs.ensure_available(session, school_id=None)
    settings = await load_pedagogy_settings(session)
    await ai_costs.consume_learner_quota(principal.user_id, settings.ai_daily_messages_per_user)
    situation = (
        await session.get(Situation, conversation.situation_id)
        if conversation.situation_id
        else None
    )
    targets = await _targets(session, conversation)
    messages = await _context(
        session, conversation, situation, text, [(k, n) for k, _, n in targets]
    )
    result = await _call_turn(session, principal, conversation, messages)
    # The turn is stored only now that the AI answered (atomic turn).
    output = result.output
    now = utcnow()
    user_msg = ConversationMessage(
        id=uuid7(),
        conversation_id=conversation.id,
        user_id=principal.user_id,
        role=MessageRole.USER,
        client_id=body.client_id,
        content=text,
        created_at=now,
    )
    session.add(user_msg)
    await session.flush()
    level = conversation.level_snapshot
    feedback = validate_feedback(
        text,
        [
            FeedbackDraft(
                category=f.category,
                original_span=f.original_span,
                correction=f.correction,
                explanation_fr=f.explanation_fr,
                natural_alternative=f.natural_alternative,
                notion_key=f.notion_key,
                notion_kind=f.notion_kind,
                severity=f.severity,
            )
            for f in output.feedback
        ],
        level,
    )
    evaluable = (
        output.utterance_evaluable and output.wrote_in_target_language and len(text.split()) >= 3
    )
    user_msg.evaluable = evaluable
    user_msg.wrote_in_target_language = output.wrote_in_target_language
    errors = [f for f in feedback if f.category in ERROR_CATEGORIES]
    conversation.user_turns += 1
    if evaluable:
        conversation.evaluated_utterances += 1
        if not errors:
            conversation.correct_utterances += 1
    if output.situation_progress == "goal_reached":
        conversation.goal_reached = True
    conversation.last_activity_at = now
    await _store_feedback(session, conversation, situation, user_msg, feedback, now)
    by_short = {k: ln for k, ln, _ in targets}
    usage = validate_usage(
        text,
        [
            UsageDraft(notion_id=u.notion_id, used=u.used, correct=u.correct, evidence=u.evidence)
            for u in output.target_notion_usage
        ],
        allowed=set(by_short),
    )
    merged = dict(conversation.target_usage)
    for u in usage:
        if not u.used:
            continue
        key = str(by_short[u.notion_id].id)
        signal = NotionSignal.CORRECT if u.correct else NotionSignal.USED_WITH_ERROR
        known = [NotionSignal(merged[key])] if key in merged else []
        worst = worst_conversation_signal([*known, signal])
        merged[key] = (worst or signal).value
    conversation.target_usage = merged
    reply = await _assistant_message(session, conversation, output)
    if output.safety_flag == "personal_data_shared":
        reply.safety_flag = "personal_data_shared"
    language.last_activity_at = now
    await session.flush()
    total = await session.scalar(
        select(func.count())
        .select_from(ConversationMessage)
        .where(ConversationMessage.conversation_id == conversation.id)
    )
    pending = (total or 0) - conversation.summarized_messages - WINDOW_MESSAGES
    needs_summary = (total or 0) > SUMMARY_AFTER_MESSAGES and (
        conversation.summary is None or pending >= SUMMARY_EVERY_MESSAGES
    )
    return await _turn_out(session, conversation, user_msg), needs_summary


async def _store_feedback(
    session: AsyncSession,
    conversation: Conversation,
    situation: Situation | None,
    message: ConversationMessage,
    feedback: list[FeedbackDraft],
    now: datetime,
) -> None:
    """Corrections are stored; errors and less natural phrasings become personal notions to
    review (path communication), counted in the recurring errors, with one SRS event per
    notion and conversation."""
    config = await engine.srs_config(session)
    encounter = engine.Encounter(
        SourceType.CONVERSATION,
        conversation.id,
        LearningPath.COMMUNICATION,
        None,
        situation.title_fr if situation else "Conversation",
    )
    for item in feedback:
        notion_id = None
        if item.category != "correct" and (item.correction or item.natural_alternative):
            less_natural = item.category == "less_natural"
            better = (item.correction or item.natural_alternative or "").strip()
            notion = await engine.personal_notion(
                session,
                user_id=conversation.user_id,
                language_code=conversation.language_code,
                kind=NotionKind.NATURAL_PHRASING if less_natural else NotionKind.ERROR_PATTERN,
                front=better,
                back=f"« {item.original_span.strip()} » → « {better} »",
                explanation=item.explanation_fr.strip()[:500] or None,
            )
            notion_id = notion.id
            row = await engine.meet(session, conversation.user_id, notion, encounter)
            await engine.record(
                session,
                row,
                ReviewInput(
                    # Deterministic id: one event per notion and conversation (§10).
                    event_id=str(uuid.uuid5(conversation.id, f"error:{notion.id}")),
                    reviewed_at=now,
                    source=ReviewSource.CONVERSATION,
                    signal=NotionSignal.LESS_NATURAL if less_natural else NotionSignal.ERROR,
                ),
                config=config,
            )
            if not less_natural:
                await engine.record_error(
                    session,
                    user_id=conversation.user_id,
                    notion=notion,
                    path=LearningPath.COMMUNICATION,
                    sample_at=now,
                )
        session.add(
            MessageFeedback(
                id=uuid7(),
                message_id=message.id,
                conversation_id=conversation.id,
                user_id=conversation.user_id,
                category=FeedbackCategory(item.category),
                original_span=item.original_span[:300],
                correction=item.correction,
                explanation_fr=item.explanation_fr[:600],
                natural_alternative=item.natural_alternative,
                notion_id=notion_id,
                severity=item.severity,
            )
        )


# --- end, detail, delete ----------------------------------------------------------------------


async def _finish(
    session: AsyncSession, conversation: Conversation, status: ConversationStatus | None = None
) -> None:
    """Close the conversation: score (DEC-022) and the target notions' SRS events (one per
    notion and conversation, worst signal)."""
    if conversation.status != ConversationStatus.ACTIVE:
        return
    now = utcnow()
    conversation.status = status or ConversationStatus.COMPLETED
    conversation.ended_at = now
    conversation.score = conversation_score(
        evaluated=conversation.evaluated_utterances, correct=conversation.correct_utterances
    )
    await _targets_to_memory(session, conversation, now)
    if conversation.status == ConversationStatus.COMPLETED and conversation.score is not None:
        await session.flush()
        # §21: a scored conversation may complete the Parcours 2 window.
        await progress.evaluate(
            session, conversation.user_id, conversation.language_code, LearningPath.COMMUNICATION
        )


async def _targets_to_memory(
    session: AsyncSession, conversation: Conversation, now: datetime
) -> None:
    if not conversation.target_usage:
        return
    config = await engine.srs_config(session)
    rows = (
        await session.scalars(
            select(LearnerNotion).where(
                LearnerNotion.id.in_([uuid.UUID(k) for k in conversation.target_usage]),
                LearnerNotion.user_id == conversation.user_id,
            )
        )
    ).all()
    for row in rows:
        signal = NotionSignal(conversation.target_usage[str(row.id)])
        if row.status.value == "suspended":
            continue
        await engine.record(
            session,
            row,
            ReviewInput(
                event_id=str(uuid.uuid5(conversation.id, f"target:{row.id}")),
                reviewed_at=now,
                source=ReviewSource.CONVERSATION,
                signal=signal,
            ),
            config=config,
        )


async def end(
    session: AsyncSession, principal: Principal, conversation_id: uuid.UUID
) -> ConversationOut:
    conversation = await _conversation(session, principal, conversation_id, lock=True)
    await _finish(session, conversation)
    await session.flush()
    return await detail(session, principal, conversation_id)


async def _messages_out(
    session: AsyncSession, conversation: Conversation, messages: list[ConversationMessage]
) -> list[MessageOut]:
    ids = [m.id for m in messages]
    feedback = (
        await session.scalars(
            select(MessageFeedback)
            .where(MessageFeedback.message_id.in_(ids))
            .order_by(MessageFeedback.created_at, MessageFeedback.id)
        )
    ).all()
    memorized = await _memorized_keys(session, conversation)
    by_message: dict[uuid.UUID, list[FeedbackOut]] = {}
    for f in feedback:
        if f.message_id is None:
            continue
        by_message.setdefault(f.message_id, []).append(
            FeedbackOut(
                category=f.category,
                original_span=f.original_span,
                correction=f.correction,
                explanation_fr=f.explanation_fr,
                natural_alternative=f.natural_alternative,
            )
        )
    from app.modules.content.notions import normalized_key

    out = []
    for m in messages:
        out.append(
            MessageOut(
                id=m.id,
                role=m.role,
                content=m.content,
                created_at=m.created_at,
                evaluable=m.evaluable,
                feedback=by_message.get(m.id, []),
                new_expressions=[
                    ExpressionOut(
                        index=i,
                        text=e.get("text", ""),
                        meaning_fr=e.get("meaning_fr", ""),
                        kind=e.get("kind", "expression"),
                        memorized=normalized_key(e.get("text", "")) in memorized,
                    )
                    for i, e in enumerate(m.new_expressions or [])
                ],
                notice=PERSONAL_DATA_NOTICE if m.safety_flag == "personal_data_shared" else None,
            )
        )
    return out


async def _memorized_keys(session: AsyncSession, conversation: Conversation) -> set[str]:
    rows = await session.scalars(
        select(Notion.normalized_key)
        .join(LearnerNotion, LearnerNotion.notion_id == Notion.id)
        .where(
            LearnerNotion.user_id == conversation.user_id,
            Notion.language_code == conversation.language_code,
            Notion.owner_id == conversation.user_id,
        )
    )
    return set(rows.all())


async def _review_list(session: AsyncSession, conversation: Conversation) -> list[TargetOut]:
    rows = await session.execute(
        select(LearnerNotion.id, Notion.front)
        .join(NotionSource, NotionSource.learner_notion_id == LearnerNotion.id)
        .join(Notion, Notion.id == LearnerNotion.notion_id)
        .where(
            NotionSource.user_id == conversation.user_id,
            NotionSource.source_type == SourceType.CONVERSATION,
            NotionSource.source_id == conversation.id,
        )
        .order_by(Notion.front)
    )
    return [TargetOut(learner_notion_id=i, front=f) for i, f in rows.all()]


def _summary_fr(c: Conversation, score: float | None) -> str:
    parts = [
        f"{c.user_turns} message{'s' if c.user_turns > 1 else ''} envoyé"
        f"{'s' if c.user_turns > 1 else ''}"
    ]
    if c.evaluated_utterances:
        parts.append(
            f"{c.correct_utterances} production{'s' if c.correct_utterances > 1 else ''} "
            f"sans erreur sur {c.evaluated_utterances} ({score:.0f} %)"
        )
    else:
        parts.append("aucune production évaluable (au moins 3 mots dans la langue étudiée)")
    if c.goal_reached:
        parts.append("objectif de la situation atteint")
    text = " ; ".join(parts) + "."
    if not counts_for_level(c.evaluated_utterances):
        text += " Il faut au moins 4 productions évaluées pour que la conversation compte "
        text += "dans l'évolution de ton niveau."
    return text[0].upper() + text[1:]


async def detail(
    session: AsyncSession, principal: Principal, conversation_id: uuid.UUID
) -> ConversationOut:
    conversation = await _conversation(session, principal, conversation_id)
    situation = (
        await session.get(Situation, conversation.situation_id)
        if conversation.situation_id
        else None
    )
    language = await session.get(Language, conversation.language_code)
    messages = (
        await session.scalars(
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == conversation.id)
            .order_by(ConversationMessage.created_at, ConversationMessage.id)
        )
    ).all()
    targets = [
        TargetOut(
            learner_notion_id=ln.id,
            front=n.front,
            usage=conversation.target_usage.get(str(ln.id), "not_used"),
        )
        for _, ln, n in await _targets(session, conversation)
    ]
    result = None
    if conversation.status != ConversationStatus.ACTIVE:
        result = ResultOut(
            score=conversation.score,
            evaluated_utterances=conversation.evaluated_utterances,
            correct_utterances=conversation.correct_utterances,
            counts_for_level=counts_for_level(conversation.evaluated_utterances),
            summary_fr=_summary_fr(conversation, conversation.score),
            notions_to_review=await _review_list(session, conversation),
        )
    return ConversationOut(
        id=conversation.id,
        language_code=conversation.language_code,
        situation=_situation_out(situation) if situation else None,
        level=conversation.level_snapshot,
        status=conversation.status,
        started_at=conversation.started_at,
        ended_at=conversation.ended_at,
        user_turns=conversation.user_turns,
        max_turns=MAX_TURNS,
        goal_reached=conversation.goal_reached,
        tts_voice=language.tts_voice_default if language else None,
        tts_rate=level_rules(conversation.level_snapshot).tts_rate,
        targets=targets,
        messages=await _messages_out(session, conversation, list(messages)),
        result=result,
    )


async def remove(session: AsyncSession, principal: Principal, conversation_id: uuid.UUID) -> None:
    """The learner deletes a conversation: its messages and corrections go, the notions it
    created stay in their memory (they are the learner's own)."""
    conversation = await _conversation(session, principal, conversation_id, lock=True)
    await _finish(session, conversation)
    await session.execute(
        delete(MessageFeedback).where(MessageFeedback.conversation_id == conversation.id)
    )
    await session.delete(conversation)
    await session.flush()


async def memorize(
    session: AsyncSession,
    principal: Principal,
    conversation_id: uuid.UUID,
    message_id: uuid.UUID,
    index: int,
) -> MemorizedOut:
    """ "Mémoriser": an expression the AI introduced becomes a flashcard (§14)."""
    conversation = await _conversation(session, principal, conversation_id)
    message = await session.scalar(
        select(ConversationMessage).where(
            ConversationMessage.id == message_id,
            ConversationMessage.conversation_id == conversation.id,
            ConversationMessage.role == MessageRole.ASSISTANT,
        )
    )
    expressions = message.new_expressions if message is not None else []
    if not 0 <= index < len(expressions):
        raise not_found()
    expression = expressions[index]
    kind = expression.get("kind", "expression")
    notion = await engine.personal_notion(
        session,
        user_id=principal.user_id,
        language_code=conversation.language_code,
        kind=_expression_kind(kind),
        front=str(expression.get("text", ""))[:200],
        back=str(expression.get("meaning_fr", ""))[:300],
        explanation=None,
    )
    situation = (
        await session.get(Situation, conversation.situation_id)
        if conversation.situation_id
        else None
    )
    known = await session.scalar(
        select(LearnerNotion.id).where(
            LearnerNotion.user_id == principal.user_id, LearnerNotion.notion_id == notion.id
        )
    )
    row = await engine.meet(
        session,
        principal.user_id,
        notion,
        engine.Encounter(
            SourceType.CONVERSATION,
            conversation.id,
            LearningPath.COMMUNICATION,
            None,
            situation.title_fr if situation else "Conversation",
        ),
    )
    await session.flush()
    return MemorizedOut(learner_notion_id=row.id, created=known is None)


def _expression_kind(value: str) -> NotionKind:
    try:
        return NotionKind(value)
    except ValueError:
        return NotionKind.EXPRESSION


# --- background jobs --------------------------------------------------------------------------


async def summarize(session: AsyncSession, conversation_id: uuid.UUID) -> str:
    """Rolling summary (DEC-037): everything before the last 8 turns, in a few lines."""
    conversation = await session.scalar(
        select(Conversation).where(Conversation.id == conversation_id).with_for_update()
    )
    if conversation is None or conversation.status != ConversationStatus.ACTIVE:
        return "skipped"
    messages = (
        await session.scalars(
            select(ConversationMessage)
            .where(ConversationMessage.conversation_id == conversation.id)
            .order_by(ConversationMessage.created_at, ConversationMessage.id)
        )
    ).all()
    upto = len(messages) - WINDOW_MESSAGES
    if upto <= conversation.summarized_messages:
        return "skipped"
    transcript = [
        {"role": m.role.value, "content": neutralize_learner(m.content)} for m in messages[:upto]
    ]
    prompt = ""
    if conversation.summary:
        prompt += (
            f"<previous_summary>{neutralize_learner(conversation.summary)}</previous_summary>\n"
        )
    prompt += f"<conversation>{_json(transcript)}</conversation>"
    try:
        # AI switched off or budget used up: the summary waits (the window still bounds it).
        await ai_costs.ensure_available(session, school_id=None)
    except AppError:
        return "skipped"
    try:
        result = await gateway.generate_structured(
            AIFeature.CONVERSATION_SUMMARY,
            [
                LLMMessage(role="system", content=_system("conversation_summary", SUMMARY_VERSION)),
                LLMMessage(role="user", content=prompt),
            ],
            ConversationSummaryOutput,
            metadata={"pseudonymous_user_id": pseudonym(conversation.user_id)},
        )
    except gateway.GatewayError as failure:
        await ai_costs.record(
            session,
            user_id=conversation.user_id,
            school_id=None,
            feature=AIUsageFeature.CONVERSATION,
            calls=failure.calls,
        )
        return "failed"
    await ai_costs.record(
        session,
        user_id=conversation.user_id,
        school_id=None,
        feature=AIUsageFeature.CONVERSATION,
        calls=result.calls,
    )
    threads = "; ".join(result.output.open_threads)
    conversation.summary = result.output.summary + (f" Open threads: {threads}" if threads else "")
    conversation.summarized_messages = upto
    return "ok"


async def purge(session: AsyncSession, today: date) -> int:
    """DEC-042: raw messages are deleted after the retention period; the conversation row
    (score, dates) and the learner's notions stay."""
    expired = select(Conversation.id).where(Conversation.purge_after < today)
    result = await session.execute(
        delete(ConversationMessage).where(ConversationMessage.conversation_id.in_(expired))
    )
    await session.execute(
        update(Conversation)
        .where(Conversation.purge_after < today, Conversation.summary.is_not(None))
        .values(summary=None)
    )
    return int(getattr(result, "rowcount", 0) or 0)

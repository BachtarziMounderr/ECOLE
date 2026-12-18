"""AI calls made for a learner (Phase 8): free-text correction and on-the-fly practice.

Only course material, the exercise and the learner's own answer are sent; never a name, an
e-mail or an internal id (AI_ARCHITECTURE §12.2). Every output is revalidated here: the score
of a free text is computed from the criteria the model marked as met, and generated exercises
go through the same schema and anchoring checks as teachers' drafts (DEC-065)."""

import json
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import utcnow
from app.core.errors import AppError
from app.core.ids import uuid7
from app.core.rate_limit import hit
from app.integrations.llm import gateway
from app.integrations.llm.types import AIFeature, LLMMessage
from app.modules.content.generation import anchored, neutralize, pseudonym
from app.modules.platform.models import AIUsage, AIUsageFeature, AIUsageStatus
from app.modules.platform.settings_store import load_pedagogy_settings
from app.prompts.open_answer_correction.v1.schema import OpenAnswerCorrection
from app.prompts.practice_generation.v1.schema import GenerationOutput

PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
CORRECTION_VERSION = "v1"
PRACTICE_VERSION = "v1"
MAX_SOURCE_CHARS = 20_000
PRACTICE_TYPES = ["mcq", "fill_blank", "matching", "ordering", "short_answer"]


def _system(name: str, version: str) -> str:
    return (PROMPTS / name / version / "system.md").read_text(encoding="utf-8")


async def record_usage(
    session: AsyncSession,
    user_id: uuid.UUID,
    school_id: uuid.UUID | None,
    feature: AIUsageFeature,
    calls: list[gateway.CallRecord],
) -> None:
    for call in calls:
        session.add(
            AIUsage(
                id=uuid7(),
                user_id=user_id,
                school_id=school_id,
                feature=feature,
                provider=call.provider,
                model=call.model,
                input_tokens=call.input_tokens,
                output_tokens=call.output_tokens,
                latency_ms=call.latency_ms,
                estimated_cost_micros=0,
                status=AIUsageStatus(call.status),
                created_at=utcnow(),
            )
        )


def ai_unavailable() -> AppError:
    return AppError(
        503,
        "ai_unavailable",
        "La correction par IA est momentanément indisponible. Réessayez dans un instant.",
    )


# --- free text --------------------------------------------------------------------------------


async def correct_free_text(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    school_id: uuid.UUID | None,
    prompt: dict[str, Any],
    answer_key: dict[str, Any],
    text: str,
    language: str,
    level: str,
) -> tuple[float, dict[str, Any]]:
    """Returns (ratio 0..1, feedback shown to the learner). Raises 503 if the AI fails and 429
    past the learner's daily AI budget (`ai_daily_messages_per_user`, shared with Parcours 2)."""
    await hit(
        "ai_learner_daily",
        str(user_id),
        limit=(await load_pedagogy_settings(session)).ai_daily_messages_per_user,
        window_seconds=86400,
    )
    words = len(text.split())
    criteria: list[str] = list(answer_key.get("criteria", []))
    exercise = {
        "instructions": prompt.get("instructions", ""),
        "language": language,
        "cefr_level": level,
        "min_words": prompt.get("min_words", 0),
        "max_words": prompt.get("max_words", 200),
        "criteria": criteria,
    }
    messages = [
        LLMMessage(role="system", content=_system("open_answer_correction", CORRECTION_VERSION)),
        LLMMessage(
            role="user",
            content=f"<exercise>{json.dumps(exercise, ensure_ascii=False)}</exercise>\n"
            f"<learner_text>\n{neutralize_learner(text)}\n</learner_text>",
        ),
    ]
    try:
        result = await gateway.generate_structured(
            AIFeature.OPEN_ANSWER_CORRECTION,
            messages,
            OpenAnswerCorrection,
            metadata={"pseudonymous_user_id": pseudonym(user_id)},
        )
    except gateway.GatewayError as failure:
        await record_usage(session, user_id, school_id, AIUsageFeature.CORRECTION, failure.calls)
        await session.commit()  # keep the usage record although the request fails
        raise ai_unavailable() from failure
    await record_usage(session, user_id, school_id, AIUsageFeature.CORRECTION, result.calls)
    output = result.output
    met = {c.index for c in output.criteria if c.met and 0 <= c.index < len(criteria)}
    ratio = len(met) / len(criteria) if criteria and output.on_topic else 0.0
    # Deterministic bounds the model cannot talk its way around (prompt injection in the
    # learner text): too short or far too long caps the item at half marks, and a text of
    # one or two words never scores.
    too_short = words < int(prompt.get("min_words", 0))
    too_long = words > int(prompt.get("max_words", 200)) * 1.5
    if too_short or too_long:
        ratio = min(ratio, 0.5)
    if words < 3:
        ratio = 0.0
    feedback = {
        "on_topic": output.on_topic,
        "too_short": too_short,
        "word_count": words,
        "criteria": [
            {
                "criterion": text_,
                "met": i in met,
                "comment": next((c.comment_fr for c in output.criteria if c.index == i), ""),
            }
            for i, text_ in enumerate(criteria)
        ],
        "corrections": [c.model_dump() for c in output.corrections],
        "feedback": output.feedback_fr,
    }
    return round(ratio, 4), feedback


def neutralize_learner(text: str) -> str:
    """The learner's text may not close our delimiter (prompt injection)."""
    return text.replace("<", "\u2039").replace(">", "\u203a")


# --- practice ---------------------------------------------------------------------------------


async def generate_practice(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    school_id: uuid.UUID | None,
    source: str,
    task: dict[str, Any],
) -> tuple[GenerationOutput, str]:
    """Raises 503 when the provider fails. Returns the output and the source sent."""
    source = source[:MAX_SOURCE_CHARS]
    messages = [
        LLMMessage(role="system", content=_system("practice_generation", PRACTICE_VERSION)),
        LLMMessage(
            role="user",
            content=f"<task>{json.dumps(task, ensure_ascii=False)}</task>\n"
            f"<lesson_source>\n{neutralize(source)}\n</lesson_source>",
        ),
    ]
    try:
        result = await gateway.generate_structured(
            AIFeature.PRACTICE_GENERATION,
            messages,
            GenerationOutput,
            metadata={"pseudonymous_user_id": pseudonym(user_id)},
        )
    except gateway.GatewayError as failure:
        await record_usage(session, user_id, school_id, AIUsageFeature.GENERATION, failure.calls)
        await session.commit()
        raise AppError(
            503,
            "ai_unavailable",
            "L'IA ne peut pas préparer d'exercices pour le moment. Réessayez dans un instant.",
        ) from failure
    await record_usage(session, user_id, school_id, AIUsageFeature.GENERATION, result.calls)
    return result.output, source


__all__ = ["PRACTICE_TYPES", "anchored", "correct_free_text", "generate_practice"]

"""Deterministic MockProvider (AI_ARCHITECTURE §3.2): valid, reproducible output with no
network and no cost, for development, CI and demonstrations.

For `content_generation` it builds real, anchored drafts from the source text: each draft
blanks the most distinctive word of one of the source's sentences. Quality is not the point;
the whole pipeline (validation, anchoring, review, publication) is exercised end to end."""

import json
import re
from typing import Any

from app.integrations.llm.types import (
    AIFeature,
    LLMRequest,
    LLMResponse,
    ProviderTimeoutError,
    ProviderUnavailableError,
)

# Tests only: "timeout" | "unavailable" | "invalid_json" | "invalid_once" | "unanchored".
SCENARIO: str | None = None

_TASK = re.compile(r"<task>(.*?)</task>", re.DOTALL)
_SOURCE = re.compile(r"<lesson_source>(.*?)</lesson_source>", re.DOTALL)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n+")
_WORD = re.compile("[^\\W\\d_][^\\W\\d_'\u2019-]{3,}")
BLANK = "___"


def _sentences(source: str) -> list[str]:
    seen: set[str] = set()
    out = []
    for raw in _SENTENCE_END.split(source):
        sentence = " ".join(raw.split())
        words = sentence.split()
        if 4 <= len(words) <= 30 and BLANK not in sentence and sentence.casefold() not in seen:
            seen.add(sentence.casefold())
            out.append(sentence)
    return out


def _target(sentence: str) -> str | None:
    words = _WORD.findall(sentence)
    return max(words, key=len) if words else None


def _distractors(word: str, pool: list[str]) -> list[str]:
    seen = {word.casefold()}
    out = []
    for candidate in pool:
        if candidate.casefold() not in seen:
            seen.add(candidate.casefold())
            out.append(candidate)
        if len(out) == 2:
            break
    return out


def _exercise(
    kind: str, sentence: str, word: str, pool: list[str], i: int
) -> dict[str, Any] | None:
    blanked = sentence.replace(word, BLANK, 1)
    common = {
        "skill": "vocabulary",
        "difficulty": 2,
        "notion_keys": [word.casefold()],
        "source_excerpt": sentence[:500],
    }
    if kind == "fill_blank":
        return {
            **common,
            "type": "fill_blank",
            "prompt": {"text": blanked},
            "answer_key": {"answers": [[word]], "explanation": f"Le texte dit : « {sentence} »"},
        }
    if kind == "short_answer":
        return {
            **common,
            "type": "short_answer",
            "prompt": {"question": f"Quel mot manque ? « {blanked} »"},
            "answer_key": {"accepted": [word]},
        }
    if kind == "ordering":
        words = sentence.rstrip(".!?").split()
        if not 2 <= len(words) <= 10 or len({w.casefold() for w in words}) != len(words):
            return None
        shown = words[1:] + words[:1]  # deterministic, never the right order
        return {
            **common,
            "skill": "grammar",
            "type": "ordering",
            "prompt": {"items": shown},
            "answer_key": {"order": [shown.index(w) for w in words]},
        }
    others = _distractors(word, pool)
    if len(others) < 2:
        return None
    options = list(others)
    correct = i % 3
    options.insert(correct, word)
    return {
        **common,
        "type": "mcq",
        "prompt": {"question": f"Complétez : « {blanked} »", "options": options},
        "answer_key": {"correct_index": correct, "explanation": f"Le texte dit : « {sentence} »"},
    }


def generate(task: dict[str, Any], source: str) -> dict[str, Any]:
    kind = task.get("kind", "exercises")
    count = max(1, min(int(task.get("count", 5)), 20))
    types = [t for t in task.get("types") or ["mcq", "fill_blank"]]
    supported = [t for t in types if t in {"mcq", "fill_blank", "short_answer", "ordering"}]
    warnings: list[str] = []
    if len(supported) < len(types):
        warnings.append(
            "Le fournisseur simulé ne produit que mcq, fill_blank, short_answer, ordering."
        )
    supported = supported or ["mcq"]
    sentences = _sentences(source)
    pool = sorted({w for s in sentences for w in _WORD.findall(s)}, key=lambda w: (-len(w), w))
    if not sentences:
        return {
            "exercises": [],
            "flashcards": [],
            "notions": [],
            "warnings": ["Texte source trop court."],
        }

    exercises: list[dict[str, Any]] = []
    flashcards: list[dict[str, Any]] = []
    notions: dict[str, dict[str, Any]] = {}
    for i, sentence in enumerate(sentences):
        if len(exercises) + len(flashcards) >= count and kind != "notions":
            break
        if kind == "notions" and len(notions) >= count:
            break
        word = _target(sentence)
        if word is None:
            continue
        key = word.casefold()
        if kind == "exercises":
            item = _exercise(supported[len(exercises) % len(supported)], sentence, word, pool, i)
            if item is None:
                continue
            exercises.append(item)
        elif kind == "flashcards":
            if key in notions:
                continue
            flashcards.append(
                {
                    "front": word,
                    "back": "(traduction à compléter)",
                    "example": sentence[:300],
                    "notion_key": key,
                }
            )
        notions.setdefault(
            key,
            {
                "kind": "vocabulary",
                "key": key,
                "front": word,
                "back": "(traduction à compléter)",
                "explanation_fr": f"Relevé dans le cours : « {sentence[:250]} »",
                "base_difficulty": 2,
            },
        )
    if SCENARIO == "unanchored":
        for item in exercises:
            item["source_excerpt"] = "This sentence does not appear anywhere in the course."
    return {
        "exercises": exercises,
        "flashcards": flashcards,
        "notions": list(notions.values()),
        "warnings": warnings,
    }


_LEARNER_TEXT = re.compile(r"<learner_text>(.*?)</learner_text>", re.DOTALL)
_EXERCISE = re.compile(r"<exercise>(.*?)</exercise>", re.DOTALL)


def correct_text(prompt: str) -> dict[str, Any]:
    """Deterministic correction: a criterion is met when the text has at least 5 words; a
    text of fewer than 3 words is off topic. Enough to exercise scoring end to end."""
    text_match, exercise_match = _LEARNER_TEXT.search(prompt), _EXERCISE.search(prompt)
    text = text_match.group(1).strip() if text_match else ""
    exercise = json.loads(exercise_match.group(1)) if exercise_match else {}
    words = len(text.split())
    met = words >= 5
    corrections = []
    if " i " in f" {text} ":
        corrections.append(
            {
                "original": "i",
                "corrected": "I",
                "category": "spelling",
                "explanation_fr": "Le pronom « I » s'écrit toujours en majuscule.",
            }
        )
    return {
        "on_topic": words >= 3,
        "criteria": [
            {
                "index": i,
                "met": met,
                "comment_fr": "Critère respecté." if met else "Développez davantage.",
            }
            for i, _ in enumerate(exercise.get("criteria", []))
        ],
        "corrections": corrections,
        "feedback_fr": "Correction simulée : relisez les critères et enrichissez votre texte."
        if not met
        else "Correction simulée : bon travail, continuez ainsi.",
    }


_BLOCK = r"<{0}>(.*?)</{0}>"
# Deterministic errors the mock "finds" (learner text -> correction).
_MOCK_ERRORS = {
    "en": [
        ("buyed", "bought", "Le verbe « buy » est irrégulier : bought."),
        ("goed", "went", "Le verbe « go » est irrégulier : went."),
        ("eated", "ate", "Le verbe « eat » est irrégulier : ate."),
        ("he go ", "he goes ", "À la 3e personne du singulier, le verbe prend -s."),
        ("she go ", "she goes ", "À la 3e personne du singulier, le verbe prend -s."),
        ("yesterday i go", "yesterday I went", "Hier = passé : on emploie le prétérit."),
    ],
    "de": [
        ("ich bin heiße", "ich heiße", "« heißen » suffit : pas de « bin »."),
        ("ich habe gegeht", "ich bin gegangen", "« gehen » forme son Perfekt avec « sein »."),
        ("du heißen", "du heißt", "À « du », le verbe se termine par -st / -t."),
    ],
}
_MOCK_REPLIES = {
    "en": [
        "Nice to meet you! How about you? What did you do last weekend?",
        "That sounds great. What are you going to do next weekend?",
        "Interesting! Why do you like it?",
        "I see. Can you tell me more about it?",
        "Well done, you reached the goal of this situation! Anything else?",
    ],
    "de": [
        "Schön, dich kennenzulernen! Und du? Was hast du am Wochenende gemacht?",
        "Super. Was möchtest du nächstes Wochenende machen?",
        "Interessant! Warum magst du das?",
        "Ich verstehe. Kannst du mehr erzählen?",
        "Sehr gut, du hast das Ziel erreicht! Noch etwas?",
    ],
}
_MOCK_EXPRESSIONS = {
    "en": {"text": "How about you?", "meaning_fr": "Et toi ?", "kind": "expression"},
    "de": {"text": "Und du?", "meaning_fr": "Et toi ?", "kind": "expression"},
}
_FRENCH_HINTS = (" je ", " est ", " bonjour", " merci", " le ", " la ", " les ", " pas ")


def _block(prompt: str, name: str) -> str:
    match = re.search(_BLOCK.format(name), prompt, re.DOTALL)
    return match.group(1).strip() if match else ""


def conversation_turn(prompt: str) -> dict[str, Any]:
    """Deterministic turn: a scripted reply per turn, errors from a small fixed list, target
    notions "used" when one of their words appears in the message."""
    profile = json.loads(_block(prompt, "learner_profile") or "{}")
    history = json.loads(_block(prompt, "history") or "[]")
    message = _block(prompt, "learner_message")
    language = profile.get("language", "en") if profile.get("language") in _MOCK_REPLIES else "en"
    lowered = f" {message.lower()} "  # lower(): same length as message
    # 0 for the opening, then 1, 2... for the learner's messages.
    opening = message.startswith("(The learner has just arrived")
    turn = 0 if opening else sum(1 for m in history if m.get("role") == "user") + 1
    feedback = []
    for wrong, right, why in _MOCK_ERRORS[language]:
        index = lowered.find(wrong)
        if index >= 0:
            span = f" {message} "[index : index + len(wrong)].strip()
            feedback.append(
                {
                    "category": "grammar",
                    "original_span": span,
                    "correction": right.strip(),
                    "explanation_fr": why,
                    "natural_alternative": None,
                    "notion_key": f"mock: {right.strip()}",
                    "notion_kind": "error_pattern",
                    "severity": "major",
                }
            )
    if not feedback:
        feedback = [{"category": "correct", "original_span": "", "explanation_fr": "Bravo !"}]
    usage = []
    for target in profile.get("target_notions", []):
        words = [w for w in re.findall(r"[^\W\d_]{4,}", str(target.get("text", "")))]
        hit = next((w for w in words if w.lower() in lowered), None)
        if hit is None:
            usage.append({"notion_id": target.get("id"), "used": False})
            continue
        start = lowered.find(hit.lower()) - 1
        usage.append(
            {
                "notion_id": target.get("id"),
                "used": True,
                "correct": feedback[0]["category"] == "correct",
                "evidence": message[start : start + len(hit)],
            }
        )
    safety = "personal_data_shared" if "@" in message or "phone" in lowered else "none"
    replies = _MOCK_REPLIES[language]
    reply = replies[min(turn, len(replies) - 1)]
    return {
        "reply": reply,
        "utterance_evaluable": len(message.split()) >= 3,
        "wrote_in_target_language": not any(h in lowered for h in _FRENCH_HINTS),
        "feedback": feedback,
        "target_notion_usage": usage,
        "new_expressions": [_MOCK_EXPRESSIONS[language]] if turn == 0 else [],
        "situation_progress": "goal_reached" if turn >= 4 else "ongoing",
        "safety_flag": safety,
    }


def conversation_summary(prompt: str) -> dict[str, Any]:
    history = json.loads(_block(prompt, "conversation") or "[]")
    return {
        "summary": f"Simulated summary: {len(history)} messages exchanged so far.",
        "open_threads": [],
    }


class MockProvider:
    name = "mock"

    async def complete(self, request: LLMRequest, model: str) -> LLMResponse:
        if SCENARIO == "timeout":
            raise ProviderTimeoutError("mock timeout")
        if SCENARIO == "unavailable":
            raise ProviderUnavailableError("mock unavailable")
        prompt = next(m.content for m in reversed(request.messages) if m.role == "user")
        is_repair = any(m.role == "assistant" for m in request.messages)
        if SCENARIO == "invalid_json" or (SCENARIO == "invalid_once" and not is_repair):
            raw = '{"exercises": [ {"type": "mcq"'
        elif request.feature == AIFeature.OPEN_ANSWER_CORRECTION:
            raw = json.dumps(correct_text(prompt), ensure_ascii=False)
        elif request.feature == AIFeature.CONVERSATION_TURN:
            raw = json.dumps(conversation_turn(prompt), ensure_ascii=False)
        elif request.feature == AIFeature.CONVERSATION_SUMMARY:
            raw = json.dumps(conversation_summary(prompt), ensure_ascii=False)
        elif request.feature in (AIFeature.CONTENT_GENERATION, AIFeature.PRACTICE_GENERATION):
            first_user = next(m.content for m in request.messages if m.role == "user")
            task_match, source_match = _TASK.search(first_user), _SOURCE.search(first_user)
            task = json.loads(task_match.group(1)) if task_match else {}
            source = source_match.group(1) if source_match else ""
            raw = json.dumps(generate(task, source), ensure_ascii=False)
        else:
            raw = "{}"
        return LLMResponse(
            raw_text=raw,
            input_tokens=len(prompt) // 4,
            output_tokens=len(raw) // 4,
            provider=self.name,
            model=model,
            latency_ms=0,
            finish_reason="stop",
        )

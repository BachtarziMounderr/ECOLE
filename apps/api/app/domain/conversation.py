"""Business checks of a conversation turn and the conversation score (AI_ARCHITECTURE §6, §8;
DEC-022). Pure: the model's output is untrusted, this decides what is kept."""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, replace

ERROR_CATEGORIES = frozenset({"grammar", "lexical", "syntax"})
MIN_UTTERANCES_FOR_LEVEL = 4  # DEC-022: a conversation counts in the level window from 4
_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")


@dataclass(frozen=True)
class LevelRules:
    max_words: int
    max_feedback: int  # corrections shown per turn
    tts_rate: float
    french_help: bool  # a short hint in French is allowed (A1-A2)


_RULES = {
    "A1": LevelRules(35, 2, 0.85, True),
    "A2": LevelRules(50, 3, 0.9, True),
    "B1": LevelRules(80, 4, 1.0, False),
    "B2": LevelRules(110, 6, 1.0, False),
    "C1": LevelRules(140, 6, 1.0, False),
    "C2": LevelRules(160, 6, 1.0, False),
}


def level_rules(level: str) -> LevelRules:
    return _RULES.get(level, _RULES["B1"])


@dataclass(frozen=True)
class FeedbackDraft:
    category: str
    original_span: str
    correction: str | None
    explanation_fr: str
    natural_alternative: str | None
    notion_key: str | None
    notion_kind: str | None
    severity: str


@dataclass(frozen=True)
class UsageDraft:
    notion_id: str
    used: bool
    correct: bool | None
    evidence: str | None


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate({0x2019: "'", 0x2018: "'"})
    return " ".join(text.casefold().split())


def in_message(span: str, message: str) -> bool:
    """The span is a real excerpt of the learner's message (spaces and case normalized)."""
    needle = _norm(span)
    return bool(needle) and needle in _norm(message)


def validate_feedback(
    message: str, items: Sequence[FeedbackDraft], level: str
) -> list[FeedbackDraft]:
    """Spans taken from the message, real corrections, no duplicates, `correct` only when
    there is no error, at most the level's cap (in the model's order of importance)."""
    kept: list[FeedbackDraft] = []
    seen: set[tuple[str, str, str]] = set()
    for item in items:
        if item.category == "correct":
            continue
        if not in_message(item.original_span, message):
            continue
        correction = (item.correction or "").strip() or None
        if item.category in ERROR_CATEGORIES and (
            correction is None or _norm(correction) == _norm(item.original_span)
        ):
            continue
        key = (item.category, _norm(item.original_span), _norm(correction or ""))
        if key in seen:
            continue
        seen.add(key)
        kept.append(replace(item, correction=correction))
    if kept:
        return kept[: level_rules(level).max_feedback]
    correct = next((i for i in items if i.category == "correct"), None)
    if correct is None:
        return []
    return [replace(correct, original_span="", correction=None)]


def validate_usage(
    message: str, items: Sequence[UsageDraft], allowed: set[str]
) -> list[UsageDraft]:
    """Usage of the target notions: known ids only, one entry per notion, evidence quoted
    from the message when the notion is said to be used."""
    kept: list[UsageDraft] = []
    seen: set[str] = set()
    for item in items:
        if item.notion_id not in allowed or item.notion_id in seen:
            continue
        if item.used:
            if item.evidence is None or not in_message(item.evidence, message):
                continue
            kept.append(replace(item, correct=bool(item.correct)))
        else:
            kept.append(replace(item, correct=None, evidence=None))
        seen.add(item.notion_id)
    return kept


def trim_reply(reply: str, level: str) -> tuple[str, bool]:
    """Past 1.5 x the level's word cap, cut at the last complete sentence that fits."""
    limit = int(level_rules(level).max_words * 1.5)
    if len(reply.split()) <= limit:
        return reply, False
    out: list[str] = []
    count = 0
    for sentence in _SENTENCE_END.split(reply.strip()):
        words = len(sentence.split())
        if count + words > limit:
            break
        out.append(sentence)
        count += words
    if not out:  # one endless sentence: hard cut
        return " ".join(reply.split()[:limit]) + "…", True
    return " ".join(out), True


def conversation_score(*, evaluated: int, correct: int) -> float | None:
    """DEC-022: evaluable utterances without a grammar/lexical/syntax error / evaluable."""
    if evaluated <= 0:
        return None
    return round(100 * correct / evaluated, 1)


def counts_for_level(evaluated: int) -> bool:
    return evaluated >= MIN_UTTERANCES_FOR_LEVEL

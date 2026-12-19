"""Bridge Parcours 1 -> Parcours 2 (DEC-028, AI_ARCHITECTURE §11). Pure: no I/O, injected now.

`select_target_notions` picks what the learner met recently at school and still has to
consolidate; `recommend_situation` picks a conversation that makes them reuse it."""

import math
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

LEARNING_STATES = frozenset({"learning", "review", "fragile"})
MAX_TARGETS = 5
CEFR_ORDER = ("A1", "A2", "B1", "B2", "C1", "C2")


@dataclass(frozen=True)
class BridgeCandidate:
    notion_id: str
    text: str  # front + back of the notion, for keyword matching
    status: str
    easiness: float
    lapses: int
    error_count: int
    last_school_seen: datetime  # latest Parcours 1 source of this notion


@dataclass(frozen=True)
class SituationProfile:
    situation_id: str
    min_level: str
    max_level: str
    keywords: Sequence[str]
    category: str


def _fragility(c: BridgeCandidate) -> float:
    weakness = max(0.0, 2.5 - c.easiness)  # 0 for a fresh card, up to 1.2 at the floor
    return 1.0 + c.lapses + 0.5 * c.error_count + weakness + (1.0 if c.status == "fragile" else 0)


def select_target_notions(
    candidates: Sequence[BridgeCandidate],
    *,
    now: datetime,
    lookback_days: int,
    limit: int = MAX_TARGETS,
) -> list[str]:
    """Notions with a school source in the last `lookback_days`, in a learning state,
    ordered by fragility x recency (ties: id), at most `limit`."""
    scored: list[tuple[float, str]] = []
    for c in candidates:
        age = (now - c.last_school_seen).total_seconds() / 86400
        if c.status not in LEARNING_STATES or age > lookback_days or age < -1:
            continue
        recency = math.exp(-max(age, 0.0) / max(lookback_days, 1))
        scored.append((_fragility(c) * recency, c.notion_id))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [notion_id for _, notion_id in scored[:limit]]


def _norm(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def situation_overlap(keywords: Sequence[str], texts: Sequence[str]) -> int:
    """How many of the texts (target notions, recurring errors) one of the keywords occurs in."""
    keys = [k for k in (_norm(k) for k in keywords) if k]
    return sum(1 for text in texts if any(k in _norm(text) for k in keys))


def level_in_range(level: str, low: str, high: str) -> bool:
    if level not in CEFR_ORDER or low not in CEFR_ORDER or high not in CEFR_ORDER:
        return False
    return CEFR_ORDER.index(low) <= CEFR_ORDER.index(level) <= CEFR_ORDER.index(high)


def recommend_situation(
    situations: Sequence[SituationProfile],
    *,
    level: str,
    targets: Sequence[str],
    recurring: Sequence[str],
    recent: Sequence[str] = (),
) -> tuple[str, str] | None:
    """(situation id, reason) among the situations open at `level`: `bridge` when one matches
    the target notions, else `recurring_errors`, else `level` (situations played recently come
    last). None when no situation fits the level."""
    open_ = [s for s in situations if level_in_range(level, s.min_level, s.max_level)]
    if not open_:
        return None
    recent_rank = {sid: i for i, sid in enumerate(recent)}

    def freshness(s: SituationProfile) -> tuple[int, int]:
        # Never played first; then the one played longest ago.
        rank = recent_rank.get(s.situation_id)
        return (0, 0) if rank is None else (1, -rank)

    for texts, reason in ((targets, "bridge"), (recurring, "recurring_errors")):
        best = max(
            open_,
            key=lambda s: (situation_overlap(s.keywords, texts), *_neg(freshness(s))),
        )
        if situation_overlap(best.keywords, texts) > 0:
            return best.situation_id, reason
    ordered = sorted(open_, key=lambda s: freshness(s))
    return ordered[0].situation_id, "level"


def _neg(pair: tuple[int, int]) -> tuple[int, int]:
    return -pair[0], -pair[1]

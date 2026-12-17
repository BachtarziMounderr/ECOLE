"""Daily review queue per language (SRS_ALGORITHM.md §11).

Interpretation notes:
- ``day_end`` (exclusive end of the learner's local day, as an aware datetime) is computed by
  the caller from the learner's timezone; a review is due today if ``due_at < day_end``.
- Overdue ratio = (now - due_at) / max(interval_days, 1); ties are broken by ``card_id``.
- New notions are not filtered by date; they are ordered by (recent P1 source first,
  ``first_seen_at``, ``card_id``).
- ``session`` interleaves one new notion after every ``new_interleave_every`` reviews; the
  remaining new notions go at the end. Re-proposing failed items at the end of a session (A6)
  is a runtime concern of the session player, not of the queue builder.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime

from .config import DEFAULT_CONFIG, SrsConfig
from .types import CardState, Status, days_between, ensure_utc

_EXCLUDED_FROM_REVIEWS = frozenset({Status.NEW, Status.SUSPENDED})


@dataclass(frozen=True, slots=True)
class QueueCandidate:
    card_id: str
    language: str
    state: CardState
    recent_p1_source: bool = False


@dataclass(frozen=True, slots=True)
class QueueLimits:
    new: int
    review: int


@dataclass(frozen=True, slots=True)
class DailyQueue:
    language: str
    reviews: tuple[str, ...]
    new: tuple[str, ...]
    session: tuple[str, ...]

    @property
    def due_count(self) -> int:
        """Number of reviews due today (feeds the §33 notification)."""
        return len(self.reviews)


def _interleave(reviews: tuple[str, ...], new: tuple[str, ...], every: int) -> tuple[str, ...]:
    session: list[str] = []
    new_index = 0
    for position, card_id in enumerate(reviews, start=1):
        session.append(card_id)
        if position % every == 0 and new_index < len(new):
            session.append(new[new_index])
            new_index += 1
    session.extend(new[new_index:])
    return tuple(session)


def _build_one(
    language: str,
    candidates: list[QueueCandidate],
    now: datetime,
    day_end: datetime,
    limits: QueueLimits,
    new_seen: int,
    every: int,
) -> DailyQueue:
    due = [
        c
        for c in candidates
        if c.state.status not in _EXCLUDED_FROM_REVIEWS
        and c.state.due_at is not None
        and c.state.due_at < day_end
    ]

    def review_key(c: QueueCandidate) -> tuple[bool, float, str]:
        assert c.state.due_at is not None
        ratio = days_between(c.state.due_at, now) / max(c.state.interval_days, 1.0)
        return (c.state.status is not Status.FRAGILE, -ratio, c.card_id)

    reviews = tuple(c.card_id for c in sorted(due, key=review_key)[: max(limits.review, 0)])

    fresh = [c for c in candidates if c.state.status is Status.NEW]
    fresh.sort(key=lambda c: (not c.recent_p1_source, c.state.first_seen_at, c.card_id))
    new = tuple(c.card_id for c in fresh[: max(limits.new - new_seen, 0)])

    return DailyQueue(language, reviews, new, _interleave(reviews, new, every))


def build_daily_queue(
    candidates: Iterable[QueueCandidate],
    now: datetime,
    day_end: datetime,
    config: SrsConfig = DEFAULT_CONFIG,
    new_seen_today: Mapping[str, int] | None = None,
    limits: Mapping[str, QueueLimits] | None = None,
) -> dict[str, DailyQueue]:
    """Today's queue for each language present in ``candidates`` (sorted by language)."""
    now, day_end = ensure_utc(now, "now"), ensure_utc(day_end, "day_end")
    by_language: dict[str, list[QueueCandidate]] = defaultdict(list)
    for candidate in candidates:
        by_language[candidate.language].append(candidate)
    default_limits = QueueLimits(config.daily_new_limit, config.daily_review_limit)
    seen = new_seen_today or {}
    per_language = limits or {}
    return {
        language: _build_one(
            language,
            by_language[language],
            now,
            day_end,
            per_language.get(language, default_limits),
            seen.get(language, 0),
            config.new_interleave_every,
        )
        for language in sorted(by_language)
    }

"""Memory curve (SRS_ALGORITHM.md §9): R(t) = exp(-t / S), S = I / ln(1 / target_retention).

This is a pedagogical estimate. A never-reviewed notion has retention 0. Retention is capped
at 1 for instants before the last review. The language average only covers notions in
``learning/review/mastered/fragile``.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from .config import DEFAULT_CONFIG, SrsConfig
from .scheduler import apply_review
from .types import (
    CardState,
    ExerciseType,
    ReviewInput,
    ReviewSource,
    SelfRating,
    Status,
    days_between,
    ensure_utc,
)

TRACKED_STATUSES = frozenset({Status.LEARNING, Status.REVIEW, Status.MASTERED, Status.FRAGILE})


@dataclass(frozen=True, slots=True)
class RetentionPoint:
    """One point of a chart: ``day_offset`` days after the curve start."""

    at: datetime
    day_offset: float
    retention: float


def stability_days(interval_days: float, target_retention: float = 0.9) -> float:
    """S such that R(interval) == target_retention (interval floored at 1 day)."""
    return max(interval_days, 1.0) / math.log(1 / target_retention)


def retention(state: CardState, at: datetime, config: SrsConfig = DEFAULT_CONFIG) -> float:
    """Predicted probability of recall of a notion at instant ``at``."""
    if state.last_reviewed_at is None:
        return 0.0
    elapsed = max(0.0, days_between(state.last_reviewed_at, ensure_utc(at, "at")))
    return math.exp(-elapsed / stability_days(state.interval_days, config.target_retention))


def _offsets(days: float, step_days: float) -> list[float]:
    if days < 0 or step_days <= 0:
        raise ValueError("days must be >= 0 and step_days > 0")
    count = math.floor(days / step_days + 1e-9)
    return [round(i * step_days, 9) for i in range(count + 1)]


def retention_curve(
    state: CardState,
    start: datetime,
    days: float,
    step_days: float = 1.0,
    config: SrsConfig = DEFAULT_CONFIG,
) -> tuple[RetentionPoint, ...]:
    """Forgetting curve of one notion "if you do not review", from ``start``."""
    start = ensure_utc(start, "start")
    points = []
    for offset in _offsets(days, step_days):
        at = start + timedelta(days=offset)
        points.append(RetentionPoint(at, offset, retention(state, at, config)))
    return tuple(points)


def average_retention(
    states: Iterable[CardState], at: datetime, config: SrsConfig = DEFAULT_CONFIG
) -> float | None:
    """Mean predicted retention over tracked notions (one language); ``None`` if none."""
    values = [retention(s, at, config) for s in states if s.status in TRACKED_STATUSES]
    return sum(values) / len(values) if values else None


def average_retention_curve(
    states: Iterable[CardState],
    start: datetime,
    days: float,
    step_days: float = 1.0,
    config: SrsConfig = DEFAULT_CONFIG,
) -> tuple[RetentionPoint, ...]:
    """Per-language projection "if you do not review" (empty when nothing is tracked)."""
    tracked = [s for s in states if s.status in TRACKED_STATUSES]
    if not tracked:
        return ()
    start = ensure_utc(start, "start")
    points = []
    for offset in _offsets(days, step_days):
        at = start + timedelta(days=offset)
        value = sum(retention(s, at, config) for s in tracked) / len(tracked)
        points.append(RetentionPoint(at, offset, value))
    return tuple(points)


def sawtooth_curve(
    history: Sequence[CardState],
    start: datetime,
    end: datetime,
    step_days: float = 1.0,
    config: SrsConfig = DEFAULT_CONFIG,
) -> tuple[RetentionPoint, ...]:
    """Per-notion sawtooth: at each point, the latest projection reviewed at or before it.

    ``history`` is the output of ``replay_history``. Points before the first review are
    omitted. Review instants that fall between two sample points are not sampled.
    """
    start, end = ensure_utc(start, "start"), ensure_utc(end, "end")
    if end < start:
        raise ValueError("end must not be before start")
    reviewed = [s for s in history if s.last_reviewed_at is not None]
    points = []
    for offset in _offsets(days_between(start, end), step_days):
        at = start + timedelta(days=offset)
        current = None
        for s in reviewed:
            if s.last_reviewed_at is not None and s.last_reviewed_at <= at:
                current = s
        if current is not None:
            points.append(RetentionPoint(at, offset, retention(current, at, config)))
    return tuple(points)


def planned_retention_curve(
    states: Iterable[CardState],
    start: datetime,
    days: float,
    step_days: float = 1.0,
    config: SrsConfig = DEFAULT_CONFIG,
) -> tuple[RetentionPoint, ...]:
    """Per-language projection "if you follow your schedule": every tracked notion is reviewed
    successfully (``good``) on its due date (or at ``start`` when already overdue)."""
    tracked = [s for s in states if s.status in TRACKED_STATUSES]
    if not tracked:
        return ()
    start = ensure_utc(start, "start")
    end = start + timedelta(days=days)
    offsets = _offsets(days, step_days)
    totals = [0.0] * len(offsets)
    for index, state in enumerate(tracked):
        history = [state]
        current = state
        step = 0
        while current.due_at is not None and current.due_at <= end and step < 400:
            when = max(current.due_at, start, current.last_reviewed_at or start)
            review = ReviewInput(
                event_id=f"plan-{index}-{step}",
                reviewed_at=when,
                source=ReviewSource.FLASHCARD,
                exercise_type=ExerciseType.FLASHCARD,
                self_rating=SelfRating.GOOD,
            )
            current = apply_review(current, review, config=config)
            history.append(current)
            step += 1
        for i, offset in enumerate(offsets):
            at = start + timedelta(days=offset)
            latest = history[0]
            for s in history:
                if s.last_reviewed_at is not None and s.last_reviewed_at <= at:
                    latest = s
            totals[i] += retention(latest, at, config)
    return tuple(
        RetentionPoint(start + timedelta(days=o), o, totals[i] / len(tracked))
        for i, o in enumerate(offsets)
    )

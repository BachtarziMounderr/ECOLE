"""Adapted SM-2 scheduler (SRS_ALGORITHM.md §6, §8). Pure and deterministic.

Interpretation notes (where the doc leaves room):
- ``apply_review`` accepts ``state=None`` for a notion never seen: the initial state is then
  built from ``notion_base_difficulty`` with ``first_seen_at = review.reviewed_at``.
- An event older than ``state.last_reviewed_at`` is rejected: the caller must run ``replay``
  (§8 "full replay"). Equal timestamps are allowed (``replay`` orders them by event id).
- Fuzz (A8) is applied after the [min, max] clamp and the result is clamped again, so the cap
  of A7 is a hard cap. The fuzz seed is ``f"{fuzz_seed}:{repetitions}:{lapses}"`` computed with
  the counters *after* the update (``fuzz_seed`` is the learner_notion id).
- A6 relearning step: the window is measured from the previous event (``last_reviewed_at``),
  compared as a strict ``<``; EF, repetitions, interval and ``due_at`` are untouched, a failed
  relearn step counts as an error (not as a lapse).
- Fragile (A9): fragile while (lapses in the last ``fragile_lapse_window_days`` >=
  ``fragile_lapses`` or errors in the last ``error_window_days`` >= ``fragile_recent_errors``)
  and ``consecutive_successes < fragile_exit_successes``. Successes include hesitations
  (q = 3), as ``consecutive_successes`` is incremented for every q >= 3 in §6.3. A new lapse
  resets the counter, hence re-enters fragile.
- Status is computed at the event time; ``recompute_status(state, now)`` refreshes it later
  (e.g. fragility expiring once old lapses leave their window).
- ``suspended`` is manual only (``suspend``/``unsuspend``); reviews still update scheduling.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from dataclasses import replace
from datetime import datetime, timedelta

from .config import DEFAULT_CONFIG, SrsConfig
from .grading import derive_grade, outcome_for_grade
from .types import CardState, Outcome, ReviewInput, Status, days_between, ensure_utc

MIN_BASE_DIFFICULTY = 1
MAX_BASE_DIFFICULTY = 5
_FUZZ_BUCKETS = 10_001


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def new_card_state(
    first_seen_at: datetime, base_difficulty: int = 3, config: SrsConfig = DEFAULT_CONFIG
) -> CardState:
    """Initial state of a learner x notion (§6.2, A2)."""
    first_seen_at = ensure_utc(first_seen_at, "first_seen_at")
    if not MIN_BASE_DIFFICULTY <= base_difficulty <= MAX_BASE_DIFFICULTY:
        raise ValueError(f"base_difficulty must be within 1..5, got {base_difficulty}")
    ef = config.initial_ef - config.difficulty_ef_step * (
        base_difficulty - config.reference_difficulty
    )
    return CardState(
        easiness=_clamp(ef, config.min_ef, config.max_ef),
        interval_days=0.0,
        repetitions=0,
        lapses=0,
        error_count=0,
        recent_errors=(),
        recent_lapses=(),
        status=Status.NEW,
        due_at=first_seen_at,
        last_reviewed_at=None,
        last_event_outcome=None,
        consecutive_successes=0,
        first_seen_at=first_seen_at,
    )


def effective_base(scheduled: float, elapsed: float | None, late_credit: float) -> float:
    """A4: base interval taking the real delay since the last review into account."""
    if elapsed is None:
        return scheduled
    if elapsed > scheduled:
        return scheduled + late_credit * (elapsed - scheduled)
    return max(elapsed, 1.0)


def deterministic_fuzz(interval: float, seed: str, ratio: float, min_interval: float) -> float:
    """A8: spread reviews by +/- ``ratio`` using a hash of ``seed`` (no unseeded randomness)."""
    if ratio == 0 or interval < min_interval:
        return interval
    digest = int(hashlib.sha256(seed.encode("utf-8")).hexdigest(), 16)
    r = (digest % _FUZZ_BUCKETS) / (_FUZZ_BUCKETS - 1)
    return round(interval * (1 + ratio * (2 * r - 1)), 2)


def _within(times: Iterable[datetime], now: datetime, window_days: float) -> tuple[datetime, ...]:
    return tuple(t for t in times if 0 <= days_between(t, now) <= window_days)


def _compute_status(state: CardState, now: datetime, config: SrsConfig) -> Status:
    lapses = len(_within(state.recent_lapses, now, config.fragile_lapse_window_days))
    errors = len(_within(state.recent_errors, now, config.error_window_days))
    unstable = lapses >= config.fragile_lapses or errors >= config.fragile_recent_errors
    if unstable and state.consecutive_successes < config.fragile_exit_successes:
        return Status.FRAGILE
    if state.repetitions == 0 and state.last_reviewed_at is None:
        return Status.NEW
    if state.repetitions < 2:
        return Status.LEARNING
    if (
        state.interval_days >= config.mastered_min_interval_days
        and state.last_event_outcome is Outcome.SUCCESS
    ):
        return Status.MASTERED
    return Status.REVIEW


def recompute_status(
    state: CardState, now: datetime, config: SrsConfig = DEFAULT_CONFIG
) -> CardState:
    """A9: status of ``state`` at instant ``now`` (``suspended`` is kept as is)."""
    if state.status is Status.SUSPENDED:
        return state
    return replace(state, status=_compute_status(state, ensure_utc(now, "now"), config))


def suspend(state: CardState) -> CardState:
    """Manually suspend a notion (excluded from queues)."""
    return replace(state, status=Status.SUSPENDED)


def unsuspend(state: CardState, now: datetime, config: SrsConfig = DEFAULT_CONFIG) -> CardState:
    """Lift a manual suspension; the status is recomputed from the scheduling state."""
    return replace(state, status=_compute_status(state, ensure_utc(now, "now"), config))


def apply_review(
    state: CardState | None,
    review: ReviewInput,
    notion_base_difficulty: int = 3,
    config: SrsConfig = DEFAULT_CONFIG,
    fuzz_seed: str = "",
) -> CardState:
    """Apply one review event to a state (§6.3) and return the new state."""
    t = review.reviewed_at
    if state is None:
        state = new_card_state(t, notion_base_difficulty, config)
    last = state.last_reviewed_at
    if last is not None and t < last:
        raise ValueError("review is older than the last applied one; use replay()")

    q = derive_grade(review, config)
    outcome = outcome_for_grade(q)
    failed = q < 3

    errors = _within(state.recent_errors, t, config.error_window_days)
    lapses = _within(state.recent_lapses, t, config.fragile_lapse_window_days)
    if failed:
        errors = (*errors, t)

    # A6: relearning step right after a failure, without double penalty.
    if (
        state.last_event_outcome is Outcome.FAILURE
        and last is not None
        and t - last < timedelta(minutes=config.relearn_window_minutes)
    ):
        relearned = replace(
            state,
            error_count=state.error_count + (1 if failed else 0),
            recent_errors=errors,
            recent_lapses=lapses,
            consecutive_successes=0 if failed else state.consecutive_successes,
            last_reviewed_at=t,
            last_event_outcome=outcome,
        )
        return recompute_status(relearned, t, config)

    elapsed = days_between(last, t) if last is not None else None
    easiness = _clamp(
        state.easiness + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02)), config.min_ef, config.max_ef
    )

    if failed:
        repetitions = 0
        lapse_count = state.lapses + 1
        error_count = state.error_count + 1
        lapses = (*lapses, t)
        consecutive = 0
        interval = config.first_interval_days
    else:
        repetitions = state.repetitions + 1
        lapse_count = state.lapses
        error_count = state.error_count
        consecutive = state.consecutive_successes + 1
        if repetitions == 1:
            interval = config.first_interval_days
        elif repetitions == 2:
            interval = (
                config.second_interval_days if q >= 4 else config.hesitation_second_interval_days
            )
        else:
            base = effective_base(state.interval_days, elapsed, config.late_review_credit)
            factor = {3: config.hesitation_factor, 4: 1.0, 5: config.easy_bonus}[q]
            interval = max(base * easiness * factor, state.interval_days)
        # A3: penalty for recent error frequency.
        k = min(len(errors), config.error_penalty_cap)
        interval = interval / (1 + config.error_penalty_per_error * k)

    interval = _clamp(interval, config.min_interval_days, config.max_interval_days)  # A7
    interval = deterministic_fuzz(
        interval,
        f"{fuzz_seed}:{repetitions}:{lapse_count}",
        config.fuzz_ratio,
        config.fuzz_min_interval_days,
    )
    interval = _clamp(interval, config.min_interval_days, config.max_interval_days)

    updated = replace(
        state,
        easiness=easiness,
        interval_days=interval,
        repetitions=repetitions,
        lapses=lapse_count,
        error_count=error_count,
        recent_errors=errors,
        recent_lapses=lapses,
        consecutive_successes=consecutive,
        due_at=t + timedelta(days=interval),
        last_reviewed_at=t,
        last_event_outcome=outcome,
    )
    return recompute_status(updated, t, config)


def _canonical(events: Iterable[ReviewInput]) -> list[ReviewInput]:
    """Sort by (reviewed_at, event_id) and drop duplicate event ids (idempotence)."""
    seen: set[str] = set()
    ordered = []
    for event in sorted(events, key=lambda e: (e.reviewed_at, e.event_id)):
        if event.event_id not in seen:
            seen.add(event.event_id)
            ordered.append(event)
    return ordered


def replay_history(
    initial_state: CardState,
    events: Iterable[ReviewInput],
    config: SrsConfig = DEFAULT_CONFIG,
    fuzz_seed: str = "",
) -> list[CardState]:
    """Every intermediate state of a full replay, in canonical order (for sawtooth curves)."""
    history = []
    state = initial_state
    for event in _canonical(events):
        state = apply_review(state, event, config=config, fuzz_seed=fuzz_seed)
        history.append(state)
    return history


def replay(
    initial_state: CardState,
    events: Iterable[ReviewInput],
    config: SrsConfig = DEFAULT_CONFIG,
    fuzz_seed: str = "",
) -> CardState:
    """Full replay (§8): the result does not depend on the arrival order of ``events``."""
    history = replay_history(initial_state, events, config, fuzz_seed)
    return history[-1] if history else initial_state

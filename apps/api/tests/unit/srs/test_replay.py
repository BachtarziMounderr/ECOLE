"""Event replay (SRS_ALGORITHM.md section 8, DEC-039): order-independent and idempotent."""

import random
from datetime import timedelta

import pytest

from app.domain.srs import (
    CardState,
    ReviewInput,
    SelfRating,
    SrsConfig,
    apply_review,
    new_card_state,
    replay,
    replay_history,
)

from .factories import T0, day, flashcard, graded


def _random_events(seed: int, count: int = 40) -> list[ReviewInput]:
    rng = random.Random(seed)  # noqa: S311 - deterministic test data
    when = T0
    events = []
    for i in range(count):
        when += timedelta(minutes=rng.choice([0, 3, 8, 60, 1440, 3 * 1440, 20 * 1440]))
        events.append(graded(when, rng.randint(1, 5), event_id=f"{seed:03d}-{i:04d}"))
    return events


def _fold_sorted(initial: CardState, events: list[ReviewInput], cfg: SrsConfig) -> CardState:
    state = initial
    for e in sorted(events, key=lambda e: (e.reviewed_at, e.event_id)):
        state = apply_review(state, e, config=cfg, fuzz_seed="card-1")
    return state


@pytest.mark.parametrize("seed", range(30))
def test_replay_is_insensitive_to_arrival_order(seed: int) -> None:
    cfg = SrsConfig()
    events = _random_events(seed)
    initial = new_card_state(T0, 3, cfg)
    expected = replay(initial, events, config=cfg, fuzz_seed="card-1")
    rng = random.Random(1000 + seed)  # noqa: S311 - deterministic test data
    for _ in range(5):
        shuffled = events[:]
        rng.shuffle(shuffled)
        assert replay(initial, shuffled, config=cfg, fuzz_seed="card-1") == expected


@pytest.mark.parametrize("seed", range(10))
def test_incremental_application_equals_full_replay(seed: int) -> None:
    cfg = SrsConfig()
    events = _random_events(seed)
    initial = new_card_state(T0, 2, cfg)
    assert _fold_sorted(initial, events, cfg) == replay(
        initial, events, config=cfg, fuzz_seed="card-1"
    )


def test_replay_is_deterministic() -> None:
    events = _random_events(7)
    initial = new_card_state(T0)
    assert replay(initial, events, fuzz_seed="x") == replay(initial, events, fuzz_seed="x")


def test_duplicate_event_ids_are_ignored() -> None:
    initial = new_card_state(T0)
    e1 = flashcard(day(0), SelfRating.GOOD, event_id="a")
    e2 = flashcard(day(1), SelfRating.GOOD, event_id="b")
    once = replay(initial, [e1, e2])
    assert replay(initial, [e1, e2, e2, e1]) == once
    assert once.repetitions == 2


def test_same_timestamp_is_ordered_by_event_id() -> None:
    initial = new_card_state(T0)
    fail = flashcard(day(1), SelfRating.AGAIN, event_id="0001")
    good = flashcard(day(1), SelfRating.GOOD, event_id="0002")
    a = replay(initial, [fail, good])
    b = replay(initial, [good, fail])
    assert a == b
    assert a.lapses == 1
    assert a.repetitions == 0  # the GOOD one is a relearn step after the failure


def test_late_arriving_older_event_changes_result_like_full_replay() -> None:
    initial = new_card_state(T0)
    first = [flashcard(day(i), SelfRating.GOOD, event_id=f"e{i}") for i in (0, 1, 7)]
    late = flashcard(day(3), SelfRating.AGAIN, event_id="late")
    full = replay(initial, [*first, late])
    assert full.lapses == 1
    assert full == replay(initial, [late, *first])


def test_replay_of_nothing_returns_initial() -> None:
    initial = new_card_state(T0)
    assert replay(initial, []) is initial


def test_replay_history_returns_each_projection() -> None:
    initial = new_card_state(T0)
    events = [flashcard(day(i), SelfRating.GOOD, event_id=f"e{i}") for i in (7, 0, 1)]
    history = replay_history(initial, events)
    assert [s.repetitions for s in history] == [1, 2, 3]
    assert history[-1] == replay(initial, events)

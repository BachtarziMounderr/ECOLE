"""Memory curve R(t) = exp(-t / S), S = I / ln(1 / 0.9) (SRS_ALGORITHM.md section 9)."""

import itertools
import math

import pytest

from app.domain.srs import (
    SelfRating,
    SrsConfig,
    Status,
    apply_review,
    average_retention,
    average_retention_curve,
    new_card_state,
    replay_history,
    retention,
    retention_curve,
    sawtooth_curve,
    stability_days,
    suspend,
)

from .factories import NO_FUZZ, T0, day, flashcard, make_state


def test_stability_matches_doc() -> None:
    assert stability_days(1.0) == pytest.approx(9.49, abs=0.01)
    assert stability_days(10.0) == pytest.approx(10 / math.log(1 / 0.9))
    assert stability_days(0.0) == pytest.approx(stability_days(1.0))  # floor at 1 day


def test_retention_is_one_at_review_and_target_at_due_date() -> None:
    s = make_state(interval_days=10.0, last_reviewed_at=day(0), repetitions=2)
    assert retention(s, day(0)) == 1.0
    assert retention(s, day(-1)) == 1.0  # never above 1
    assert retention(s, day(10)) == pytest.approx(0.9)
    cfg = SrsConfig(target_retention=0.8)
    assert retention(s, day(10), cfg) == pytest.approx(0.8)


def test_retention_of_never_reviewed_card_is_zero() -> None:
    assert retention(new_card_state(T0), day(1)) == 0.0


def test_retention_curve_is_monotonic_decreasing() -> None:
    s = make_state(interval_days=6.0, last_reviewed_at=day(0), repetitions=2)
    points = retention_curve(s, day(0), days=30)
    assert len(points) == 31
    assert points[0].day_offset == 0 and points[-1].day_offset == 30
    assert points[0].at == day(0) and points[-1].at == day(30)
    values = [p.retention for p in points]
    assert all(a > b for a, b in itertools.pairwise(values))
    half = retention_curve(s, day(0), days=2, step_days=0.5)
    assert [p.day_offset for p in half] == [0, 0.5, 1.0, 1.5, 2.0]


def test_retention_curve_rejects_bad_steps() -> None:
    s = make_state(interval_days=6.0, last_reviewed_at=day(0))
    with pytest.raises(ValueError):
        retention_curve(s, day(0), days=-1)
    with pytest.raises(ValueError):
        retention_curve(s, day(0), days=3, step_days=0)


def test_longer_interval_means_slower_forgetting() -> None:
    short = make_state(interval_days=2.0, last_reviewed_at=day(0))
    long = make_state(interval_days=20.0, last_reviewed_at=day(0))
    assert retention(long, day(5)) > retention(short, day(5))


def test_average_retention_only_counts_tracked_statuses() -> None:
    tracked = [
        make_state(interval_days=10.0, last_reviewed_at=day(0), status=st)
        for st in (Status.LEARNING, Status.REVIEW, Status.MASTERED, Status.FRAGILE)
    ]
    ignored = [new_card_state(T0), suspend(tracked[0])]
    avg = average_retention([*tracked, *ignored], day(10))
    assert avg == pytest.approx(0.9)
    assert average_retention(ignored, day(10)) is None


def test_average_retention_curve() -> None:
    states = [
        make_state(interval_days=i, last_reviewed_at=day(0), status=Status.REVIEW)
        for i in (1.0, 5.0, 30.0)
    ]
    curve = average_retention_curve(states, day(0), days=30)
    assert len(curve) == 31
    assert curve[0].retention == 1.0
    values = [p.retention for p in curve]
    assert all(a > b for a, b in itertools.pairwise(values))
    assert average_retention_curve([new_card_state(T0)], day(0), days=3) == ()


def test_sawtooth_curve_rises_after_each_review() -> None:
    initial = new_card_state(T0)
    events = [flashcard(day(i), SelfRating.GOOD, event_id=f"e{i}") for i in (0, 1, 7)]
    history = replay_history(initial, events, config=NO_FUZZ)
    curve = sawtooth_curve(history, day(0), day(20), step_days=0.5)
    by_offset = {p.day_offset: p.retention for p in curve}
    assert by_offset[0] == 1.0
    assert by_offset[0.5] < 1.0
    assert by_offset[1.0] == 1.0  # review at J1
    assert by_offset[6.5] < by_offset[7.0] == 1.0  # review at J7
    # Before the first review there is no point.
    assert sawtooth_curve(history, day(-2), day(0), step_days=1)[0].day_offset == 2
    assert sawtooth_curve([], day(0), day(3)) == ()
    with pytest.raises(ValueError):
        sawtooth_curve(history, day(3), day(0))


def test_retention_after_apply_review_is_one() -> None:
    s = apply_review(None, flashcard(day(0), SelfRating.GOOD))
    assert retention(s, day(0)) == 1.0
    assert retention(s, day(1)) == pytest.approx(0.9)


def test_planned_curve_keeps_memory_above_the_no_review_curve() -> None:
    from app.domain.srs import planned_retention_curve

    states = [
        make_state(
            interval_days=1.0,
            last_reviewed_at=day(0),
            repetitions=1,
            status=Status.LEARNING,
            due_at=day(1),
        ),
        make_state(
            interval_days=6.0,
            last_reviewed_at=day(-2),
            repetitions=2,
            status=Status.REVIEW,
            due_at=day(4),
        ),
    ]
    planned = planned_retention_curve(states, day(0), days=30, config=NO_FUZZ)
    idle = average_retention_curve(states, day(0), days=30, config=NO_FUZZ)
    assert len(planned) == len(idle) == 31
    assert all(p.retention >= i.retention - 1e-9 for p, i in zip(planned, idle, strict=True))
    # Reviewing on the due date keeps the average around the target retention.
    assert min(p.retention for p in planned) >= 0.85
    assert idle[-1].retention < 0.5


def test_planned_curve_is_empty_without_tracked_notions() -> None:
    from app.domain.srs import planned_retention_curve

    assert planned_retention_curve([new_card_state(T0)], day(0), days=10) == ()
    assert planned_retention_curve([], day(0), days=10) == ()

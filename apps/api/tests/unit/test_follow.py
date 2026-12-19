"""Follow-up indicators (Phase 12): regularity, weeks, alerts."""

from datetime import UTC, date, datetime, timedelta

from app.domain.follow import (
    StudentSignals,
    mean,
    regularity_pct,
    student_alert,
    week_start,
    week_starts,
)

NOW = datetime(2026, 12, 19, 10, tzinfo=UTC)  # a Saturday


def test_regularity() -> None:
    assert regularity_pct(0, 0) is None
    assert regularity_pct(9, 1) == 90.0
    assert regularity_pct(0, 4) == 0.0
    assert regularity_pct(2, 1) == 66.7


def test_weeks_start_on_monday() -> None:
    assert week_start(NOW) == date(2026, 12, 14)
    assert week_starts(NOW, 3) == [date(2026, 11, 30), date(2026, 12, 7), date(2026, 12, 14)]


def test_mean() -> None:
    assert mean([]) is None
    assert mean([50.0, 75.0, 100.0]) == 75.0


def _signals(**kw: object) -> StudentSignals:
    base = {
        "avg_score": 80.0,
        "lessons_attempted": 3,
        "last_activity_at": NOW - timedelta(days=1),
        "enrolled_at": NOW - timedelta(days=60),
    }
    base.update(kw)
    return StudentSignals(**base)  # type: ignore[arg-type]


def test_alerts() -> None:
    rules = {"now": NOW, "low_threshold": 50.0, "inactive_days": 14}
    assert student_alert(_signals(), **rules) is None  # type: ignore[arg-type]
    assert student_alert(_signals(avg_score=40.0), **rules) == "low_score"  # type: ignore[arg-type]
    # One weak lesson is not "in difficulty" yet.
    assert student_alert(_signals(avg_score=40.0, lessons_attempted=1), **rules) is None  # type: ignore[arg-type]
    old = NOW - timedelta(days=20)
    assert student_alert(_signals(last_activity_at=old), **rules) == "inactive"  # type: ignore[arg-type]
    # Never active: counted from the enrolment.
    fresh = _signals(
        last_activity_at=None,
        lessons_attempted=0,
        avg_score=None,
        enrolled_at=NOW - timedelta(days=3),
    )
    assert student_alert(fresh, **rules) is None  # type: ignore[arg-type]

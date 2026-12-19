"""Follow-up indicators (Phase 12, §30, §31): pure helpers shared by the learner's progress
page and the teacher's class follow-up. No I/O; the clock is passed in."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta


def regularity_pct(done: int, overdue: int) -> float | None:
    """REQ-PROG-007 / REQ-TCH-012: reviews done over the period vs reviews that were due
    (done + still overdue). None when nothing was due."""
    total = done + overdue
    if total <= 0:
        return None
    return round(100 * done / total, 1)


def week_start(moment: datetime) -> date:
    day = moment.date()
    return day - timedelta(days=day.weekday())


def week_starts(now: datetime, weeks: int) -> list[date]:
    """The Mondays of the last `weeks` weeks, oldest first, the current week included."""
    current = week_start(now)
    return [current - timedelta(weeks=i) for i in range(weeks - 1, -1, -1)]


def mean(values: Iterable[float]) -> float | None:
    items = list(values)
    return round(sum(items) / len(items), 1) if items else None


@dataclass(frozen=True)
class StudentSignals:
    avg_score: float | None  # mean of the best scores of the lessons attempted
    lessons_attempted: int
    last_activity_at: datetime | None
    enrolled_at: datetime


def student_alert(
    s: StudentSignals, *, now: datetime, low_threshold: float, inactive_days: int
) -> str | None:
    """REQ-TCH-001: "élèves en difficulté". `low_score` when at least two lessons were
    attempted and their average is under the threshold; `inactive` when nothing happened in
    Parcours 1 for `inactive_days` (counted from the enrolment for a new student)."""
    if s.lessons_attempted >= 2 and s.avg_score is not None and s.avg_score < low_threshold:
        return "low_score"
    reference = s.last_activity_at or s.enrolled_at
    if now - reference >= timedelta(days=inactive_days):
        return "inactive"
    return None

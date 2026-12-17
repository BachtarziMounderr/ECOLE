"""Daily queue per language (SRS_ALGORITHM.md section 11)."""

from datetime import timedelta

from app.domain.srs import (
    CardState,
    Outcome,
    QueueCandidate,
    QueueLimits,
    SrsConfig,
    Status,
    build_daily_queue,
    new_card_state,
    suspend,
)

from .factories import T0, day, make_state

NOW = day(10, minutes=60)
DAY_END = day(11) - timedelta(hours=8)  # local midnight expressed in UTC (example)


def _due(due_in_days: float, interval: float = 10.0, status: Status = Status.REVIEW) -> CardState:
    return make_state(
        interval_days=interval,
        repetitions=2,
        last_reviewed_at=NOW + timedelta(days=due_in_days - interval),
        due_at=NOW + timedelta(days=due_in_days),
        last_event_outcome=Outcome.SUCCESS,
        status=status,
    )


def _new(first_seen_days: float) -> CardState:
    return new_card_state(day(first_seen_days))


def test_reviews_are_due_today_and_ordered_fragile_then_overdue_ratio() -> None:
    candidates = [
        QueueCandidate("late-small", "en", _due(-2, interval=10)),  # ratio 0.2
        QueueCandidate("late-big", "en", _due(-5, interval=5)),  # ratio 1.0
        QueueCandidate("fragile", "en", _due(-0.1, interval=1, status=Status.FRAGILE)),
        QueueCandidate("later-today", "en", _due(0.2)),  # due before day end
        QueueCandidate("tomorrow", "en", _due(3)),
        QueueCandidate("suspended", "en", suspend(_due(-3))),
        QueueCandidate("learning", "en", _due(-1, interval=1, status=Status.LEARNING)),
    ]
    q = build_daily_queue(candidates, NOW, DAY_END)["en"]
    assert q.reviews == ("fragile", "late-big", "learning", "late-small", "later-today")
    assert q.new == ()
    assert q.due_count == 5


def test_ties_are_broken_by_card_id() -> None:
    candidates = [QueueCandidate(cid, "en", _due(-1)) for cid in ("c", "a", "b")]
    assert build_daily_queue(candidates, NOW, DAY_END)["en"].reviews == ("a", "b", "c")


def test_review_limit_per_language() -> None:
    candidates = [QueueCandidate(f"en-{i:03d}", "en", _due(-1)) for i in range(150)]
    candidates += [QueueCandidate(f"de-{i:03d}", "de", _due(-1)) for i in range(5)]
    queues = build_daily_queue(candidates, NOW, DAY_END)
    assert len(queues["en"].reviews) == 100
    assert len(queues["de"].reviews) == 5
    assert list(queues) == ["de", "en"]


def test_new_cards_ordering_and_limit() -> None:
    candidates = [QueueCandidate(f"n{i:02d}", "en", _new(i)) for i in range(15)]
    candidates.append(QueueCandidate("p1-recent", "en", _new(14), recent_p1_source=True))
    candidates.append(QueueCandidate("p1-old", "en", _new(1), recent_p1_source=True))
    q = build_daily_queue(candidates, NOW, DAY_END)["en"]
    assert len(q.new) == 10
    assert q.new[:3] == ("p1-old", "p1-recent", "n00")
    assert q.reviews == ()


def test_new_seen_today_reduces_new_quota() -> None:
    candidates = [QueueCandidate(f"n{i:02d}", "en", _new(i)) for i in range(15)]
    candidates += [QueueCandidate(f"d{i:02d}", "de", _new(i)) for i in range(15)]
    queues = build_daily_queue(candidates, NOW, DAY_END, new_seen_today={"en": 7, "de": 30})
    assert len(queues["en"].new) == 3
    assert queues["de"].new == ()


def test_custom_limits_per_language() -> None:
    candidates = [QueueCandidate(f"r{i}", "de", _due(-1)) for i in range(5)]
    candidates += [QueueCandidate(f"n{i}", "de", _new(i)) for i in range(5)]
    q = build_daily_queue(candidates, NOW, DAY_END, limits={"de": QueueLimits(new=1, review=2)})[
        "de"
    ]
    assert (len(q.reviews), len(q.new)) == (2, 1)
    cfg = SrsConfig(daily_new_limit=2, daily_review_limit=3)
    q = build_daily_queue(candidates, NOW, DAY_END, config=cfg)["de"]
    assert (len(q.reviews), len(q.new)) == (3, 2)


def test_session_interleaves_one_new_per_four_reviews() -> None:
    candidates = [QueueCandidate(f"r{i}", "en", _due(-1 - i * 0.01)) for i in range(9)]
    candidates += [QueueCandidate(f"n{i}", "en", _new(i)) for i in range(4)]
    q = build_daily_queue(candidates, NOW, DAY_END)["en"]
    r, n = q.reviews, q.new
    assert q.session == (
        *r[0:4],
        n[0],
        *r[4:8],
        n[1],
        r[8],
        n[2],
        n[3],
    )


def test_languages_are_isolated() -> None:
    candidates = [
        QueueCandidate("en-1", "en", _due(-1)),
        QueueCandidate("de-1", "de", _new(0)),
    ]
    queues = build_daily_queue(candidates, NOW, DAY_END)
    assert queues["en"].reviews == ("en-1",) and queues["en"].new == ()
    assert queues["de"].new == ("de-1",) and queues["de"].reviews == ()


def test_empty_input() -> None:
    assert build_daily_queue([], NOW, DAY_END) == {}


def test_card_without_due_date_is_skipped() -> None:
    s = make_state(status=Status.REVIEW, due_at=None, repetitions=2, last_reviewed_at=T0)
    assert build_daily_queue([QueueCandidate("x", "en", s)], NOW, DAY_END)["en"].reviews == ()

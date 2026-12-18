import uuid

from app.domain.unlocking import unlocked_lessons

A, B, C = (uuid.uuid4() for _ in range(3))


def test_free_order_opens_every_lesson() -> None:
    assert unlocked_lessons([A, B, C], passed=set(), sequential=False) == {A, B, C}


def test_sequential_opens_only_the_first_lesson_at_start() -> None:
    assert unlocked_lessons([A, B, C], passed=set(), sequential=True) == {A}


def test_passing_a_lesson_opens_the_next_one() -> None:
    assert unlocked_lessons([A, B, C], passed={A}, sequential=True) == {A, B}
    assert unlocked_lessons([A, B, C], passed={A, B}, sequential=True) == {A, B, C}


def test_a_gap_stops_the_chain() -> None:
    # C passed earlier (e.g. lessons reordered later) does not open what follows an unpassed B.
    assert unlocked_lessons([A, B, C], passed={C}, sequential=True) == {A}


def test_no_lessons() -> None:
    assert unlocked_lessons([], passed=set(), sequential=True) == set()

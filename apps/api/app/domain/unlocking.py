"""Which lessons of a course a learner may open (§8, REQ-P1-*). Pure: no I/O.

With sequential unlocking, the first lesson is open and each following one opens once the
previous lesson is passed (evaluation threshold, Phase 8). Without it, every lesson is open.
"""

from collections.abc import Sequence, Set


def unlocked_lessons[T](ordered: Sequence[T], *, passed: Set[T], sequential: bool) -> set[T]:
    if not sequential:
        return set(ordered)
    unlocked: set[T] = set()
    for lesson in ordered:
        unlocked.add(lesson)
        if lesson not in passed:
            break
    return unlocked

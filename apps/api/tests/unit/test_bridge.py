from datetime import UTC, datetime, timedelta

from app.domain.bridge import (
    BridgeCandidate,
    SituationProfile,
    recommend_situation,
    select_target_notions,
    situation_overlap,
)

NOW = datetime(2026, 12, 19, 12, tzinfo=UTC)


def cand(
    key: str,
    *,
    days_ago: float = 1,
    status: str = "learning",
    lapses: int = 0,
    errors: int = 0,
    easiness: float = 2.5,
    text: str = "",
) -> BridgeCandidate:
    return BridgeCandidate(
        notion_id=key,
        text=text or key,
        status=status,
        easiness=easiness,
        lapses=lapses,
        error_count=errors,
        last_school_seen=NOW - timedelta(days=days_ago),
    )


def test_only_recent_school_notions_in_learning_states() -> None:
    picked = select_target_notions(
        [
            cand("recent"),
            cand("old", days_ago=20),
            cand("new", status="new"),
            cand("mastered", status="mastered"),
            cand("suspended", status="suspended"),
            cand("fragile", status="fragile"),
            cand("review", status="review"),
        ],
        now=NOW,
        lookback_days=14,
    )
    assert set(picked) == {"recent", "fragile", "review"}


def test_fragile_and_recent_first_and_capped_at_five() -> None:
    items = [cand(f"n{i}", days_ago=i + 1) for i in range(8)]
    items.append(cand("weak", days_ago=10, status="fragile", lapses=3, errors=4, easiness=1.4))
    picked = select_target_notions(items, now=NOW, lookback_days=14)
    assert len(picked) == 5
    assert picked[0] == "weak"
    assert picked[1:] == ["n0", "n1", "n2", "n3"]


def test_ties_are_deterministic() -> None:
    items = [cand("b"), cand("a"), cand("c")]
    assert select_target_notions(items, now=NOW, lookback_days=14) == ["a", "b", "c"]


def test_overlap_matches_keywords_in_notion_text() -> None:
    assert situation_overlap(["going to", "plans"], ["be going to", "he / she + -s"]) == 1
    assert situation_overlap(["Weekend"], ["Tell me about last WEEKEND"]) == 1
    assert situation_overlap([], ["anything"]) == 0
    assert situation_overlap(["  "], ["anything"]) == 0


def situation(
    sid: str, lo: str, hi: str, keywords: list[str], category: str = "daily_life"
) -> SituationProfile:
    return SituationProfile(
        situation_id=sid, min_level=lo, max_level=hi, keywords=keywords, category=category
    )


def test_recommendation_prefers_the_bridge_then_errors_then_level() -> None:
    sits = [
        situation("cafe", "A1", "B1", ["order", "would like"]),
        situation("plans", "A2", "B2", ["going to", "future"]),
        situation("job", "B2", "C2", ["interview", "going to"]),
    ]
    rec = recommend_situation(sits, level="B1", targets=["be going to"], recurring=[])
    assert rec == ("plans", "bridge")
    rec = recommend_situation(sits, level="B1", targets=[], recurring=["I would like a tea"])
    assert rec == ("cafe", "recurring_errors")
    rec = recommend_situation(sits, level="A1", targets=["be going to"], recurring=[])
    assert rec == ("cafe", "level")  # "plans" starts at A2: out of range
    assert recommend_situation([], level="B1", targets=[], recurring=[]) is None


def test_recommendation_rotates_away_from_recent_situations() -> None:
    sits = [situation("a", "A1", "C2", []), situation("b", "A1", "C2", [])]
    assert recommend_situation(sits, level="B1", targets=[], recurring=[]) == ("a", "level")
    rec = recommend_situation(sits, level="B1", targets=[], recurring=[], recent=["a"])
    assert rec == ("b", "level")

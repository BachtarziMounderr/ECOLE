from app.domain.conversation import (
    FeedbackDraft,
    UsageDraft,
    conversation_score,
    counts_for_level,
    level_rules,
    trim_reply,
    validate_feedback,
    validate_usage,
)


def fb(category: str, span: str = "", correction: str | None = None) -> FeedbackDraft:
    return FeedbackDraft(
        category=category,
        original_span=span,
        correction=correction,
        explanation_fr="pourquoi",
        natural_alternative=None,
        notion_key=None,
        notion_kind=None,
        severity="major",
    )


MESSAGE = "Yesterday I go to the market and I buyed apples."


def test_level_rules_follow_the_cefr_table() -> None:
    assert level_rules("A1").max_words == 35
    assert level_rules("A1").max_feedback == 2
    assert level_rules("A1").tts_rate == 0.85
    assert level_rules("B1").max_feedback == 4
    assert level_rules("C2").max_words == 160
    assert level_rules("zz").max_words == 80  # unknown -> B1 defaults


def test_spans_must_come_from_the_learner_message() -> None:
    items = validate_feedback(
        MESSAGE,
        [
            fb("grammar", "I go", "I went"),
            fb("lexical", "I flew to Paris", "x"),  # hallucinated span: dropped
            fb("grammar", "  i   BUYED ", "I bought"),  # normalized space/case match
        ],
        level="B1",
    )
    assert [i.original_span for i in items] == ["I go", "  i   BUYED "]


def test_correct_is_ignored_next_to_errors_and_kept_alone() -> None:
    items = validate_feedback(MESSAGE, [fb("correct"), fb("grammar", "I go", "I went")], "B1")
    assert [i.category for i in items] == ["grammar"]
    items = validate_feedback("I went home.", [fb("correct"), fb("correct")], "B1")
    assert [i.category for i in items] == ["correct"]


def test_duplicates_and_level_cap() -> None:
    items = validate_feedback(
        MESSAGE,
        [
            fb("grammar", "I go", "I went"),
            fb("grammar", "I go", "I went"),
            fb("grammar", "buyed", "bought"),
            fb("lexical", "market", "the market"),
            fb("syntax", "apples", "some apples"),
        ],
        level="A1",
    )
    assert len(items) == 2
    assert items[0].original_span == "I go"


def test_errors_need_a_correction_that_differs() -> None:
    items = validate_feedback(
        MESSAGE,
        [fb("grammar", "I go", None), fb("grammar", "I go", "I go"), fb("less_natural", "I go")],
        "B1",
    )
    assert [i.category for i in items] == ["less_natural"]


def test_usage_keeps_known_notions_with_real_evidence() -> None:
    usage = validate_usage(
        MESSAGE,
        [
            UsageDraft(notion_id="n1", used=True, correct=False, evidence="I go"),
            UsageDraft(notion_id="other", used=True, correct=True, evidence="I go"),
            UsageDraft(notion_id="n2", used=True, correct=True, evidence="I swam"),
            UsageDraft(notion_id="n3", used=False, correct=None, evidence=None),
            UsageDraft(notion_id="n1", used=True, correct=True, evidence="market"),
        ],
        allowed={"n1", "n2", "n3"},
    )
    assert [(u.notion_id, u.used, u.correct) for u in usage] == [
        ("n1", True, False),
        ("n3", False, None),
    ]


def test_reply_is_cut_at_a_sentence_end_past_one_and_a_half_times_the_cap() -> None:
    short = "Hello there. How are you?"
    assert trim_reply(short, "A1") == (short, False)
    long = " ".join(["Word word word word word."] * 20)  # 100 words
    text, cut = trim_reply(long, "A1")  # cap 35 * 1.5 = 52 words
    assert cut
    assert text.endswith(".")
    assert len(text.split()) <= 52


def test_conversation_score_dec_022() -> None:
    assert conversation_score(evaluated=0, correct=0) is None
    assert conversation_score(evaluated=4, correct=3) == 75.0
    assert not counts_for_level(3)
    assert counts_for_level(4)

"""Structured output of `conversation_turn` v1 (AI_ARCHITECTURE §7.1). Untrusted: the backend
revalidates every item (spans, notion ids, caps) before anything is stored."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

FeedbackCategory = Literal["correct", "grammar", "lexical", "syntax", "less_natural"]
NotionKind = Literal[
    "vocabulary",
    "expression",
    "grammar_rule",
    "concept",
    "sentence_structure",
    "natural_phrasing",
    "error_pattern",
]


class _Out(BaseModel):
    model_config = ConfigDict(extra="ignore")


class FeedbackItem(_Out):
    category: FeedbackCategory
    original_span: str = Field(default="", max_length=300)
    correction: str | None = Field(default=None, max_length=300)
    explanation_fr: str = Field(default="", max_length=600)
    natural_alternative: str | None = Field(default=None, max_length=300)
    notion_key: str | None = Field(default=None, max_length=80)
    notion_kind: NotionKind | None = None
    severity: Literal["minor", "major"] = "major"


class NewExpression(_Out):
    text: str = Field(min_length=1, max_length=120)
    meaning_fr: str = Field(min_length=1, max_length=200)
    kind: Literal["vocabulary", "expression", "natural_phrasing", "sentence_structure"]


class TargetNotionUsage(_Out):
    notion_id: str = Field(max_length=64)
    used: bool
    correct: bool | None = None
    evidence: str | None = Field(default=None, max_length=300)


class ConversationTurnOutput(_Out):
    # Generous cap: an over-long reply is trimmed by the backend (trim_reply), not rejected,
    # so a learner cannot force failing (refunded) calls by asking for a long text.
    reply: str = Field(min_length=1, max_length=6000)
    utterance_evaluable: bool
    wrote_in_target_language: bool
    feedback: list[FeedbackItem] = Field(default_factory=list, max_length=6)
    target_notion_usage: list[TargetNotionUsage] = Field(default_factory=list, max_length=5)
    new_expressions: list[NewExpression] = Field(default_factory=list, max_length=5)
    situation_progress: Literal["ongoing", "goal_reached", "off_topic"] = "ongoing"
    safety_flag: Literal["none", "inappropriate_content", "personal_data_shared", "distress"] = (
        "none"
    )

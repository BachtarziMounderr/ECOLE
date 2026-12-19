"""Structured output of `conversation_summary` v1 (AI_ARCHITECTURE §7.2)."""

from pydantic import BaseModel, ConfigDict, Field


class ConversationSummaryOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    summary: str = Field(max_length=1200)
    open_threads: list[str] = Field(default_factory=list, max_length=5)

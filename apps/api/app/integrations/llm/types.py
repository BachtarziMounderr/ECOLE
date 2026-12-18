"""Provider-neutral LLM contracts (AI_ARCHITECTURE §3). Business code depends on these, never
on a vendor SDK (DEC-036); vendor adapters live next to this file (Gemini: DEC-068)."""

import enum
from typing import Any, Literal, Protocol

from pydantic import BaseModel, Field


class AIFeature(enum.StrEnum):
    CONVERSATION_TURN = "conversation_turn"
    CONVERSATION_SUMMARY = "conversation_summary"
    OPEN_ANSWER_CORRECTION = "open_answer_correction"
    CONTENT_GENERATION = "content_generation"
    PRACTICE_GENERATION = "practice_generation"


class LLMMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


class LLMRequest(BaseModel):
    feature: AIFeature
    messages: list[LLMMessage]
    output_schema: dict[str, Any]  # JSON Schema of the expected output
    max_output_tokens: int
    temperature: float
    timeout_s: float
    metadata: dict[str, str] = Field(default_factory=dict)


class LLMResponse(BaseModel):
    raw_text: str
    input_tokens: int
    output_tokens: int
    provider: str
    model: str
    latency_ms: int
    finish_reason: str


class LLMProvider(Protocol):
    name: str

    async def complete(self, request: LLMRequest, model: str) -> LLMResponse: ...


class AIError(Exception):
    """Normalized failures; `code` is what jobs and the UI report."""

    code = "ai_error"


class ProviderTimeoutError(AIError):
    code = "provider_timeout"


class ProviderUnavailableError(AIError):
    code = "provider_unavailable"


class ProviderRateLimitedError(AIError):
    code = "provider_rate_limited"


class OutputValidationError(AIError):
    code = "invalid_output"


class AIDisabledError(AIError):
    code = "ai_disabled"

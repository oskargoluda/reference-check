"""Schemas of the check in which the LLM searches the web for a reference."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel


class WebSearchHit(BaseModel):
    title: str
    url: str
    snippet: str = ""


class LlmCheckStatus(StrEnum):
    FOUND = "found"
    NOT_FOUND = "not_found"
    # The evidence did not settle it, or the LLM's answer could not be trusted.
    UNKNOWN = "unknown"
    # The LLM server could not be used at all.
    ERROR = "error"


class LlmStepKind(StrEnum):
    REASONING = "reasoning"
    MESSAGE = "message"
    SEARCH = "search"
    ANSWER = "answer"
    ERROR = "error"


class LlmStep(BaseModel):
    """One entry of the log of what the LLM did with a reference."""

    kind: LlmStepKind
    text: str
    query: str | None = None
    hits: list[WebSearchHit] = []


class LlmVerdict(BaseModel):
    """The final answer the prompt asks the LLM for. Validated, because LLM output is untrusted."""

    status: Literal["found", "not_found", "unknown"]
    url: str | None = None
    title: str | None = None
    explanation: str = ""


class LlmCheckResult(BaseModel):
    status: LlmCheckStatus
    url: str | None = None
    title: str | None = None
    explanation: str | None = None
    steps: list[LlmStep] = []

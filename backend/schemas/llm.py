"""Schemas of a chat with an LLM that can call tools (OpenAI chat completions format)."""

from typing import Literal

from pydantic import BaseModel


class FunctionCall(BaseModel):
    name: str
    # A JSON object as a string, as the model produced it; it may well be malformed.
    arguments: str


class ToolCall(BaseModel):
    id: str
    type: Literal["function"] = "function"
    function: FunctionCall


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: str | None = None
    tool_calls: list[ToolCall] | None = None
    tool_call_id: str | None = None


class ToolFunction(BaseModel):
    name: str
    description: str
    # JSON Schema of the arguments, generated from a Pydantic model.
    parameters: dict[str, object]


class ToolDefinition(BaseModel):
    type: Literal["function"] = "function"
    function: ToolFunction


class ChatReply(BaseModel):
    message: ChatMessage
    # What a reasoning model thought before answering. Logged, never sent back to the model.
    reasoning: str | None = None

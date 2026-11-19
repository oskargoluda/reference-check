"""LM Studio client, through its OpenAI-compatible chat completions endpoint."""

from collections.abc import Sequence

import httpx
from pydantic import BaseModel, ValidationError

from backend.core.exceptions import LlmError
from backend.schemas.llm import ChatMessage, ChatReply, ToolCall, ToolDefinition


class _Message(BaseModel):
    content: str | None = None
    tool_calls: list[ToolCall] | None = None
    reasoning_content: str | None = None


class _Choice(BaseModel):
    message: _Message


class _Completion(BaseModel):
    choices: list[_Choice]


class LmStudioClient:
    def __init__(
        self, base_url: str, model: str | None, timeout_seconds: float, temperature: float
    ) -> None:
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._model = model
        self._timeout_seconds = timeout_seconds
        self._temperature = temperature

    async def chat(
        self, messages: Sequence[ChatMessage], tools: Sequence[ToolDefinition] = ()
    ) -> ChatReply:
        payload: dict[str, object] = {
            "messages": [message.model_dump(exclude_none=True) for message in messages],
            "temperature": self._temperature,
        }
        if self._model:
            payload["model"] = self._model
        if tools:
            payload["tools"] = [tool.model_dump() for tool in tools]

        try:
            async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                response = await client.post(self._url, json=payload)
        except httpx.HTTPError as exc:
            raise LlmError("LM Studio could not be reached. Is its server running?") from exc
        if response.is_error:
            raise LlmError(f"LM Studio answered with HTTP {response.status_code}: {response.text}")

        try:
            completion = _Completion.model_validate_json(response.content)
        except ValidationError as exc:
            raise LlmError("LM Studio returned a response in an unexpected format.") from exc
        if not completion.choices:
            raise LlmError("LM Studio returned no answer.")

        message = completion.choices[0].message
        return ChatReply(
            message=ChatMessage(
                role="assistant",
                content=message.content,
                # An empty list would make the next request invalid for some models.
                tool_calls=message.tool_calls or None,
            ),
            reasoning=message.reasoning_content or None,
        )

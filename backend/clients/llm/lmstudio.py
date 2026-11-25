"""LM Studio client, through its OpenAI-compatible chat completions endpoint."""

import asyncio
import logging
from collections.abc import Sequence

import httpx
from pydantic import BaseModel, ValidationError

from backend.core.exceptions import LlmError
from backend.schemas.llm import ChatMessage, ChatReply, ToolCall, ToolDefinition

logger = logging.getLogger(__name__)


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
        self,
        base_url: str,
        model: str | None,
        timeout_seconds: float,
        temperature: float,
        max_retries: int = 2,
        retry_delay_seconds: float = 2.0,
    ) -> None:
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._model = model
        self._timeout_seconds = timeout_seconds
        self._temperature = temperature
        self._max_retries = max_retries
        self._retry_delay_seconds = retry_delay_seconds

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

        response = await self._post(payload)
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
                tool_calls=message.tool_calls or None,
            ),
            reasoning=message.reasoning_content or None,
        )

    async def _post(self, payload: dict[str, object]) -> httpx.Response:
        """POST, retrying connection failures; a timeout is not retried."""
        attempt = 0
        while True:
            try:
                async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                    return await client.post(self._url, json=payload)
            except httpx.TimeoutException as exc:
                raise LlmError(
                    f"LM Studio did not answer within {self._timeout_seconds:g} seconds."
                ) from exc
            except httpx.HTTPError as exc:
                if attempt >= self._max_retries:
                    raise LlmError(
                        "LM Studio could not be reached after "
                        f"{attempt + 1} attempts ({type(exc).__name__}: {exc}). "
                        "Is its server running?"
                    ) from exc
                attempt += 1
                logger.warning(
                    "LM Studio request failed (%s: %s), retry %d/%d",
                    type(exc).__name__,
                    exc,
                    attempt,
                    self._max_retries,
                )
                await asyncio.sleep(self._retry_delay_seconds * attempt)

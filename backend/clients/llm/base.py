"""Interface of the LLM the services talk to."""

from collections.abc import Sequence
from typing import Protocol

from backend.schemas.llm import ChatMessage, ChatReply, ToolDefinition


class LlmClient(Protocol):
    async def chat(
        self, messages: Sequence[ChatMessage], tools: Sequence[ToolDefinition] = ()
    ) -> ChatReply:
        """Send the conversation and return the model's next message.

        The reply either calls some of `tools` or answers in plain content.
        Raises LlmError when the server cannot be reached or answers with garbage.
        """
        ...

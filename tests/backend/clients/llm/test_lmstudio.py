import httpx
import pytest
import respx

from backend.clients.llm.lmstudio import LmStudioClient
from backend.core.exceptions import LlmError
from backend.schemas.llm import ChatMessage

URL = "http://lm.test/v1/chat/completions"
ANSWER = {"choices": [{"message": {"content": "hi"}}]}


def _client(max_retries: int = 2) -> LmStudioClient:
    return LmStudioClient(
        "http://lm.test/v1", None, 5.0, 0.1, max_retries=max_retries, retry_delay_seconds=0
    )


async def _chat(client: LmStudioClient) -> str | None:
    reply = await client.chat([ChatMessage(role="user", content="x")])
    return reply.message.content


@respx.mock
async def test_retries_after_connection_error_and_returns_answer() -> None:
    route = respx.post(URL).mock(
        side_effect=[httpx.ConnectError("refused"), httpx.Response(200, json=ANSWER)]
    )

    assert await _chat(_client()) == "hi"
    assert route.call_count == 2


@respx.mock
async def test_raises_after_retries_are_exhausted() -> None:
    route = respx.post(URL).mock(side_effect=httpx.ConnectError("refused"))

    with pytest.raises(LlmError, match="after 3 attempts"):
        await _chat(_client())
    assert route.call_count == 3


@respx.mock
async def test_does_not_retry_a_timeout() -> None:
    route = respx.post(URL).mock(side_effect=httpx.ReadTimeout("slow"))

    with pytest.raises(LlmError, match="did not answer"):
        await _chat(_client())
    assert route.call_count == 1

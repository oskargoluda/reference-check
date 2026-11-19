"""Lets the LLM search the web for a reference and judge whether the cited work exists.

The LLM has no internet access: it asks for searches through the `web_search` tool, this service
runs them and hands the results back. Its verdict is only accepted when it is backed by those
results (see `_result`), and every step is recorded so the user can see what the LLM did.
"""

import logging
import re

from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from backend.clients.llm.base import LlmClient
from backend.clients.web_search.base import WebSearchClient
from backend.core.exceptions import LlmError, SourceError
from backend.schemas.llm import ChatMessage, ToolCall, ToolDefinition, ToolFunction
from backend.schemas.llm_check import (
    LlmCheckResult,
    LlmCheckStatus,
    LlmStep,
    LlmStepKind,
    LlmVerdict,
    WebSearchHit,
)
from backend.schemas.reference import Reference

logger = logging.getLogger(__name__)

_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL)
_HITS = TypeAdapter(list[WebSearchHit])
_LOG_TEXT_LIMIT = 300

_LAST_TURN = "You have no searches left. Give your final answer now, as the JSON object only."
_RETRY = (
    "That was not a valid final answer. Reply with the JSON object only, exactly as described: "
    '{"status": ..., "url": ..., "title": ..., "explanation": ...}'
)


class _WebSearchArgs(BaseModel):
    query: str = Field(min_length=1, description="What to search for, as typed into a browser.")


_WEB_SEARCH_TOOL = ToolDefinition(
    function=ToolFunction(
        name="web_search",
        description="Search the web. Returns the top results, each with title, URL and snippet.",
        parameters=_WebSearchArgs.model_json_schema(),
    )
)


class _CheckLog:
    """The steps of one check: returned to the user and written to the application log."""

    def __init__(self, reference_index: int) -> None:
        self._reference_index = reference_index
        self.steps: list[LlmStep] = []
        self.searches = 0
        # Result URLs the LLM has seen: a "found" verdict must cite one of them.
        self.hits_by_url: dict[str, WebSearchHit] = {}

    def add(
        self,
        kind: LlmStepKind,
        text: str,
        query: str | None = None,
        hits: list[WebSearchHit] | None = None,
    ) -> None:
        self.steps.append(LlmStep(kind=kind, text=text, query=query, hits=hits or []))
        logger.info("Reference %d | %s | %s", self._reference_index, kind.value, _shortened(text))

    def add_search(self, query: str, hits: list[WebSearchHit]) -> None:
        self.searches += 1
        for hit in hits:
            self.hits_by_url[_normalized_url(hit.url)] = hit
        self.add(LlmStepKind.SEARCH, f"Searched {query!r}: {len(hits)} results", query, hits)
        for hit in hits:
            logger.debug("Reference %d |   %s <%s>", self._reference_index, hit.title, hit.url)


class LlmReferenceCheckService:
    def __init__(
        self, llm: LlmClient, search: WebSearchClient, system_prompt: str, max_steps: int
    ) -> None:
        self._llm = llm
        self._search = search
        self._system_prompt = system_prompt
        self._max_steps = max_steps

    async def check(self, reference: Reference) -> LlmCheckResult:
        log = _CheckLog(reference.index)
        log.add(LlmStepKind.MESSAGE, f"Checking: {reference.raw_text}")
        try:
            verdict = await self._converse(reference, log)
        except LlmError as exc:
            log.add(LlmStepKind.ERROR, str(exc))
            return LlmCheckResult(
                status=LlmCheckStatus.ERROR, explanation=str(exc), steps=log.steps
            )
        result = _result(verdict, log)
        logger.info(
            "Reference %d | verdict %s | %s",
            reference.index,
            result.status.value,
            _shortened(result.explanation or ""),
        )
        return result

    async def _converse(self, reference: Reference, log: _CheckLog) -> LlmVerdict | None:
        """Run the conversation until the LLM gives a valid verdict; None if it never does."""
        messages = [
            ChatMessage(role="system", content=self._system_prompt),
            ChatMessage(
                role="user",
                content=reference.model_dump_json(
                    exclude={"index", "issues"}, exclude_defaults=True
                ),
            ),
        ]
        retried = False
        for step in range(self._max_steps):
            is_last = step == self._max_steps - 1
            if is_last:
                messages.append(ChatMessage(role="user", content=_LAST_TURN))
            reply = await self._llm.chat(messages, () if is_last else (_WEB_SEARCH_TOOL,))
            messages.append(reply.message)
            if reply.reasoning:
                log.add(LlmStepKind.REASONING, reply.reasoning.strip())

            if reply.message.tool_calls and not is_last:
                if reply.message.content and reply.message.content.strip():
                    log.add(LlmStepKind.MESSAGE, reply.message.content.strip())
                for call in reply.message.tool_calls:
                    messages.append(await self._run_tool(call, log))
                continue

            content = reply.message.content or ""
            log.add(LlmStepKind.ANSWER, content.strip() or "(empty answer)")
            verdict = _parsed_verdict(content)
            if verdict is not None:
                return verdict
            # LLM output is untrusted: one retry for a malformed answer, then give up.
            if retried:
                return None
            retried = True
            log.add(LlmStepKind.ERROR, "The answer is not valid JSON; asking once more.")
            messages.append(ChatMessage(role="user", content=_RETRY))
        return None

    async def _run_tool(self, call: ToolCall, log: _CheckLog) -> ChatMessage:
        """Execute one tool call and return the message that carries its result to the LLM."""
        if call.function.name != _WEB_SEARCH_TOOL.function.name:
            log.add(LlmStepKind.ERROR, f"The LLM called an unknown tool: {call.function.name}")
            return _tool_reply(call, f"Unknown tool {call.function.name!r}. Use web_search.")
        try:
            args = _WebSearchArgs.model_validate_json(call.function.arguments)
        except ValidationError:
            log.add(LlmStepKind.ERROR, f"Invalid web_search arguments: {call.function.arguments}")
            return _tool_reply(call, 'Invalid arguments. Expected {"query": "..."}.')

        try:
            hits = await self._search.search(args.query)
        except SourceError as exc:
            log.add(LlmStepKind.ERROR, f"Search {args.query!r} failed: {exc}", args.query)
            return _tool_reply(call, f"The search failed: {exc}")
        log.add_search(args.query, hits)
        if not hits:
            return _tool_reply(call, "No results.")
        return _tool_reply(call, _HITS.dump_json(hits).decode())


def _result(verdict: LlmVerdict | None, log: _CheckLog) -> LlmCheckResult:
    """Turn the verdict into a result, trusting it only as far as the search results back it."""
    if verdict is None:
        return LlmCheckResult(
            status=LlmCheckStatus.UNKNOWN,
            explanation="The LLM gave no valid answer.",
            steps=log.steps,
        )
    if verdict.status == "found":
        hit = log.hits_by_url.get(_normalized_url(verdict.url)) if verdict.url else None
        if hit is None:
            return LlmCheckResult(
                status=LlmCheckStatus.UNKNOWN,
                explanation="The LLM said the work was found but did not cite a URL from the "
                f"search results. Its explanation: {verdict.explanation}",
                steps=log.steps,
            )
        # Title and URL come from the search result, not from the LLM's retelling of it.
        return LlmCheckResult(
            status=LlmCheckStatus.FOUND,
            url=hit.url,
            title=hit.title,
            explanation=verdict.explanation,
            steps=log.steps,
        )
    if verdict.status == "not_found" and log.searches == 0:
        return LlmCheckResult(
            status=LlmCheckStatus.UNKNOWN,
            explanation="The LLM said the work was not found without a successful search. "
            f"Its explanation: {verdict.explanation}",
            steps=log.steps,
        )
    return LlmCheckResult(
        status=LlmCheckStatus(verdict.status),
        explanation=verdict.explanation,
        steps=log.steps,
    )


def _parsed_verdict(content: str) -> LlmVerdict | None:
    """Models wrap JSON in <think> blocks or Markdown fences, so take the outermost {...}."""
    text = _THINK_RE.sub("", content)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end < start:
        return None
    try:
        return LlmVerdict.model_validate_json(text[start : end + 1])
    except ValidationError:
        return None


def _tool_reply(call: ToolCall, content: str) -> ChatMessage:
    return ChatMessage(role="tool", tool_call_id=call.id, content=content)


def _normalized_url(url: str) -> str:
    return url.strip().rstrip("/").casefold()


def _shortened(text: str) -> str:
    flat = " ".join(text.split())
    return flat if len(flat) <= _LOG_TEXT_LIMIT else f"{flat[:_LOG_TEXT_LIMIT]}…"

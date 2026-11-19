"""Interface of a general web search engine, the tool the LLM searches with."""

from typing import Protocol

from backend.schemas.llm_check import WebSearchHit


class WebSearchClient(Protocol):
    name: str

    async def search(self, query: str) -> list[WebSearchHit]:
        """Return the top results for `query`.

        Raises SourceError when the engine cannot be reached or answers with something unusable.
        """
        ...

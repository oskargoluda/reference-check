"""SearXNG client (https://docs.searxng.org/dev/search_api.html).

SearXNG runs locally (docker-compose.yml) and forwards each query to general search engines
(Google, Bing, Brave, ...), so no key or account is needed.
"""

from pydantic import BaseModel, ValidationError

from backend.clients.sources.http import RateLimitedHttpClient
from backend.core.exceptions import SourceError
from backend.schemas.llm_check import WebSearchHit


class _Result(BaseModel):
    url: str
    title: str = ""
    content: str | None = None


class _Response(BaseModel):
    results: list[_Result] = []
    # Pairs of [engine, reason], e.g. ["duckduckgo", "CAPTCHA"].
    unresponsive_engines: list[list[str]] = []


class SearxngSearch:
    name = "SearXNG"

    def __init__(
        self,
        base_url: str,
        timeout_seconds: float,
        min_interval_seconds: float,
        max_results: int,
        categories: str,
    ) -> None:
        self._url = f"{base_url.rstrip('/')}/search"
        self._max_results = max_results
        self._categories = categories
        self._http = RateLimitedHttpClient(self.name, timeout_seconds, min_interval_seconds)

    async def search(self, query: str) -> list[WebSearchHit]:
        # 403 means the JSON format is not enabled in settings.yml; SourceError says HTTP 403.
        exchange = await self._http.get(
            self._url, {"q": query, "format": "json", "categories": self._categories}
        )
        try:
            response = _Response.model_validate_json(exchange.response_body)
        except ValidationError as exc:
            raise SourceError("SearXNG returned a response in an unexpected format.") from exc

        if not response.results and response.unresponsive_engines:
            # Every engine failing is not the same as "nothing exists": report it as an error.
            reasons = ", ".join(" ".join(engine) for engine in response.unresponsive_engines)
            raise SourceError(f"No search engine behind SearXNG answered ({reasons}).")
        return [
            WebSearchHit(title=r.title, url=r.url, snippet=" ".join((r.content or "").split()))
            for r in response.results[: self._max_results]
        ]

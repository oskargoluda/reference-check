"""HTTP access shared by the reference sources: pacing, one retry on HTTP 429, caching."""

import asyncio
import time

import httpx

from backend.core.exceptions import SourceError
from backend.schemas.verification import SourceQuery

_CACHE_LIMIT = 256


class RateLimitedHttpClient:
    def __init__(
        self,
        source_name: str,
        timeout_seconds: float,
        min_interval_seconds: float,
        headers: dict[str, str] | None = None,
    ) -> None:
        self._source_name = source_name
        self._timeout_seconds = timeout_seconds
        self._min_interval_seconds = min_interval_seconds
        self._headers = {"User-Agent": "reference-check", **(headers or {})}
        # Sources allow only a request every so often, so all requests go through one lock.
        self._lock = asyncio.Lock()
        self._last_request_at: float | None = None
        # Identical lookups (e.g. the same reference cited twice) are answered without a request.
        self._cache: dict[tuple[str, tuple[tuple[str, str], ...]], SourceQuery] = {}

    async def get(
        self,
        url: str,
        params: dict[str, str],
        allowed_statuses: frozenset[int] = frozenset(),
        headers: dict[str, str] | None = None,
        cache: bool = True,
    ) -> SourceQuery:
        """GET and return the exchange. Raises SourceError on any other error status.

        `allowed_statuses` lists error codes that are a normal answer, e.g. 404 for an unknown DOI.
        `headers` are added for this request only (a token that is not known at construction).
        They are not part of the cache key, so they must not change what the server answers.
        `cache=False` skips the cache for large responses, which would fill the memory.
        """
        key = (url, tuple(sorted(params.items())))
        if cache and key in self._cache:
            return self._cache[key]

        async with self._lock:
            response = await self._send(url, params, headers)
            if response.status_code == httpx.codes.TOO_MANY_REQUESTS:
                # One bounded retry after a longer pause; then give up on this reference.
                await asyncio.sleep(max(self._min_interval_seconds, 1.0) * 2)
                response = await self._send(url, params, headers)

        if response.is_error and response.status_code not in allowed_statuses:
            raise SourceError(f"{self._source_name} answered with HTTP {response.status_code}.")
        query = SourceQuery(
            url=str(response.request.url),
            status_code=response.status_code,
            response_body=response.text,
        )
        if cache:
            if len(self._cache) >= _CACHE_LIMIT:
                self._cache.pop(next(iter(self._cache)))
            self._cache[key] = query
        return query

    async def _send(
        self, url: str, params: dict[str, str], headers: dict[str, str] | None
    ) -> httpx.Response:
        await self._wait_for_turn()
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout_seconds, headers={**self._headers, **(headers or {})}
            ) as client:
                return await client.get(url, params=params)
        except httpx.HTTPError as exc:
            raise SourceError(f"{self._source_name} could not be reached.") from exc
        finally:
            self._last_request_at = time.monotonic()

    async def _wait_for_turn(self) -> None:
        if self._last_request_at is None:
            return
        remaining = self._min_interval_seconds - (time.monotonic() - self._last_request_at)
        if remaining > 0:
            await asyncio.sleep(remaining)

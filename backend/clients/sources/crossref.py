"""Crossref REST API client (https://api.crossref.org/swagger-ui/index.html)."""

import html
import re
from urllib.parse import quote

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.clients.sources.http import RateLimitedHttpClient
from backend.clients.sources.identifiers import bare_orcid_ids
from backend.core.exceptions import SourceError
from backend.schemas.reference import ParsedReference
from backend.schemas.verification import SearchResult, SourceRecord

_TAG_RE = re.compile(r"<[^>]+>")
# Crossref ranks a whole citation string well, but a long one only adds noise.
_MAX_QUERY_CHARS = 500
_SELECT = "DOI,title,author,container-title,volume,page,article-number,issued"


class _Author(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    family: str | None = None
    given: str | None = None
    # Organisations have only a name.
    name: str | None = None
    # A URL ("https://orcid.org/0000-..."), present only when the publisher supplied it.
    orcid: str | None = Field(default=None, alias="ORCID")


class _Issued(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    date_parts: list[list[int | None]] = Field(default=[], alias="date-parts")


class _Work(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    doi: str = Field(alias="DOI")
    title: list[str] = []
    author: list[_Author] = []
    container_title: list[str] = Field(default=[], alias="container-title")
    volume: str | None = None
    page: str | None = None
    article_number: str | None = Field(default=None, alias="article-number")
    issued: _Issued | None = None


class _WorkMessage(BaseModel):
    message: _Work


class _WorkListMessage(BaseModel):
    class _Items(BaseModel):
        items: list[_Work]

    message: _Items


class CrossrefSource:
    name = "Crossref"

    def __init__(
        self,
        base_url: str,
        timeout_seconds: float,
        min_interval_seconds: float,
        max_results: int,
        contact_email: str | None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._max_results = max_results
        self._contact_email = contact_email
        self._http = RateLimitedHttpClient(self.name, timeout_seconds, min_interval_seconds)

    def can_search(self, reference: ParsedReference) -> bool:
        return bool(reference.doi or reference.raw_text.strip())

    async def search(self, reference: ParsedReference) -> SearchResult:
        if reference.doi:
            return await self._lookup_doi(reference.doi.strip())
        return await self._search_citation(reference.raw_text)

    async def _lookup_doi(self, doi: str) -> SearchResult:
        query = await self._http.get(
            f"{self._base_url}/{quote(doi, safe='/')}",
            self._polite_params({}),
            # An unknown DOI is an answer ("no such work"), not a failure.
            allowed_statuses=frozenset({404}),
        )
        if query.status_code == 404:
            return SearchResult(records=[], queries=[query])
        try:
            work = _WorkMessage.model_validate_json(query.response_body).message
        except ValidationError as exc:
            raise SourceError("Crossref returned a response in an unexpected format.") from exc
        return SearchResult(records=_to_records([work]), queries=[query])

    async def _search_citation(self, citation: str) -> SearchResult:
        params = {
            "query.bibliographic": " ".join(citation.split())[:_MAX_QUERY_CHARS],
            "rows": str(self._max_results),
            "select": _SELECT,
        }
        query = await self._http.get(self._base_url, self._polite_params(params))
        try:
            works = _WorkListMessage.model_validate_json(query.response_body).message.items
        except ValidationError as exc:
            raise SourceError("Crossref returned a response in an unexpected format.") from exc
        return SearchResult(records=_to_records(works), queries=[query])

    def _polite_params(self, params: dict[str, str]) -> dict[str, str]:
        if self._contact_email:
            return {**params, "mailto": self._contact_email}
        return params


def _to_records(works: list[_Work]) -> list[SourceRecord]:
    records: list[SourceRecord] = []
    for work in works:
        title = _clean(work.title[0]) if work.title else ""
        # A record without a title cannot be compared with anything.
        if not title:
            continue
        records.append(
            SourceRecord(
                source=CrossrefSource.name,
                url=f"https://doi.org/{work.doi}",
                title=title,
                authors=_author_names(work.author),
                published=_published(work.issued),
                doi=work.doi,
                container=_clean(work.container_title[0]) if work.container_title else None,
                volume=work.volume,
                page=work.page or work.article_number,
                author_orcids=bare_orcid_ids([a.orcid for a in work.author]),
            )
        )
    return records


def _author_names(authors: list[_Author]) -> list[str]:
    names = [" ".join(part for part in (a.given, a.family) if part) or a.name for a in authors]
    return [name for name in names if name]


def _published(issued: _Issued | None) -> str | None:
    if issued is None or not issued.date_parts:
        return None
    parts: list[str] = []
    for index, value in enumerate(issued.date_parts[0]):
        if value is None:
            break
        parts.append(f"{value:04d}" if index == 0 else f"{value:02d}")
    return "-".join(parts) or None


def _clean(text: str) -> str:
    """Crossref titles carry markup (<i>) and HTML entities (&amp;)."""
    return " ".join(html.unescape(_TAG_RE.sub("", text)).split())

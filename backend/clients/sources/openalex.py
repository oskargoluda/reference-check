"""OpenAlex API client (https://help.openalex.org/api)."""

import html
import re
from urllib.parse import quote

from pydantic import BaseModel, ValidationError

from backend.clients.sources.http import RateLimitedHttpClient
from backend.clients.sources.identifiers import bare_orcid_ids
from backend.core.exceptions import SourceError
from backend.schemas.reference import ParsedReference
from backend.schemas.verification import SearchResult, SourceQuery, SourceRecord

_TAG_RE = re.compile(r"<[^>]+>")
_DOI_PREFIX_RE = re.compile(r"^https?://(?:dx\.)?doi\.org/", re.IGNORECASE)
_VERSION_SUFFIX_RE = re.compile(r"v\d+$")
# OpenAlex stores arXiv preprints under DataCite DOIs: 10.48550/arxiv.<id>.
_ARXIV_DOI_RE = re.compile(r"^10\.48550/arxiv\.(.+)$", re.IGNORECASE)
_API_KEY_RE = re.compile(r"(api_key=)[^&]*")
# A long title only adds noise to the search.
_MAX_QUERY_CHARS = 500
_SELECT = "id,doi,title,publication_date,publication_year,authorships,primary_location,biblio"


class _Author(BaseModel):
    display_name: str | None = None
    # A URL ("https://orcid.org/0000-..."), present when OpenAlex knows the author's ORCID.
    orcid: str | None = None


class _Authorship(BaseModel):
    author: _Author


class _Venue(BaseModel):
    display_name: str | None = None


class _Location(BaseModel):
    source: _Venue | None = None


class _Biblio(BaseModel):
    volume: str | None = None
    first_page: str | None = None
    last_page: str | None = None


class _Work(BaseModel):
    id: str
    doi: str | None = None
    title: str | None = None
    publication_date: str | None = None
    publication_year: int | None = None
    authorships: list[_Authorship] = []
    primary_location: _Location | None = None
    biblio: _Biblio | None = None


class _WorkList(BaseModel):
    results: list[_Work]


class OpenAlexSource:
    name = "OpenAlex"

    def __init__(
        self,
        base_url: str,
        timeout_seconds: float,
        min_interval_seconds: float,
        max_results: int,
        contact_email: str | None,
        api_key: str | None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._max_results = max_results
        self._contact_email = contact_email
        self._api_key = api_key
        self._http = RateLimitedHttpClient(self.name, timeout_seconds, min_interval_seconds)

    def can_search(self, reference: ParsedReference) -> bool:
        # The raw citation string is not searched: OpenAlex matches titles, not whole citations.
        return bool(reference.doi or reference.arxiv_id or reference.title)

    async def search(self, reference: ParsedReference) -> SearchResult:
        if reference.doi:
            return await self._lookup_doi(_DOI_PREFIX_RE.sub("", reference.doi.strip()))
        if reference.arxiv_id:
            arxiv_id = _VERSION_SUFFIX_RE.sub("", reference.arxiv_id.strip())
            return await self._lookup_doi(f"10.48550/arXiv.{arxiv_id}")
        return await self._search_title(reference.title or "")

    async def _lookup_doi(self, doi: str) -> SearchResult:
        query = await self._http.get(
            f"{self._base_url}/https://doi.org/{quote(doi, safe='/')}",
            self._with_credentials({"select": _SELECT}),
            # An unknown DOI is an answer ("no such work"), not a failure.
            allowed_statuses=frozenset({404}),
        )
        if query.status_code == 404:
            return SearchResult(records=[], queries=[self._without_key(query)])
        try:
            work = _Work.model_validate_json(query.response_body)
        except ValidationError as exc:
            raise SourceError("OpenAlex returned a response in an unexpected format.") from exc
        return SearchResult(records=_to_records([work]), queries=[self._without_key(query)])

    async def _search_title(self, title: str) -> SearchResult:
        params = {
            # Quotes would turn the title into a phrase query; operators are plain words here.
            "search.title": " ".join(title.replace('"', " ").split())[:_MAX_QUERY_CHARS],
            "per_page": str(self._max_results),
            "select": _SELECT,
        }
        query = await self._http.get(self._base_url, self._with_credentials(params))
        try:
            works = _WorkList.model_validate_json(query.response_body).results
        except ValidationError as exc:
            raise SourceError("OpenAlex returned a response in an unexpected format.") from exc
        return SearchResult(records=_to_records(works), queries=[self._without_key(query)])

    def _with_credentials(self, params: dict[str, str]) -> dict[str, str]:
        credentials: dict[str, str] = {}
        if self._contact_email:
            credentials["mailto"] = self._contact_email
        if self._api_key:
            credentials["api_key"] = self._api_key
        return {**params, **credentials}

    @staticmethod
    def _without_key(query: SourceQuery) -> SourceQuery:
        """The exchange is shown to the user for debugging; the API key must not be."""
        return query.model_copy(update={"url": _API_KEY_RE.sub(r"\1***", query.url)})


def _to_records(works: list[_Work]) -> list[SourceRecord]:
    records: list[SourceRecord] = []
    for work in works:
        title = _clean(work.title) if work.title else ""
        # A record without a title cannot be compared with anything.
        if not title:
            continue
        doi = _DOI_PREFIX_RE.sub("", work.doi) if work.doi else None
        arxiv_match = _ARXIV_DOI_RE.match(doi) if doi else None
        venue = work.primary_location.source if work.primary_location else None
        records.append(
            SourceRecord(
                source=OpenAlexSource.name,
                url=f"https://doi.org/{doi}" if doi else work.id,
                title=title,
                authors=[a.author.display_name for a in work.authorships if a.author.display_name],
                published=work.publication_date
                or (str(work.publication_year) if work.publication_year else None),
                arxiv_id=arxiv_match.group(1) if arxiv_match else None,
                doi=doi,
                container=venue.display_name if venue else None,
                volume=work.biblio.volume if work.biblio else None,
                page=_pages(work.biblio),
                author_orcids=bare_orcid_ids([a.author.orcid for a in work.authorships]),
            )
        )
    return records


def _pages(biblio: _Biblio | None) -> str | None:
    if biblio is None or not biblio.first_page:
        return None
    if biblio.last_page and biblio.last_page != biblio.first_page:
        return f"{biblio.first_page}-{biblio.last_page}"
    return biblio.first_page


def _clean(text: str) -> str:
    """OpenAlex titles can carry markup (<i>) and HTML entities (&amp;)."""
    return " ".join(html.unescape(_TAG_RE.sub("", text)).split())

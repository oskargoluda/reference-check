"""ORCID public API client (https://info.orcid.org/documentation/api-tutorials/).

ORCID is a registry of researchers, not of works: a work "exists" here when somebody has put it in
their profile. So the lookup has three steps: the search returns the iDs of the profiles that
hold the work, `/works` lists what one profile holds, `/work/<put-code>` describes one work.

The API answers anonymously. Client credentials (free, public API) only raise the daily quota.
"""

import asyncio
import html
import re
import unicodedata
from difflib import SequenceMatcher

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.clients.sources.http import RateLimitedHttpClient
from backend.clients.sources.identifiers import bare_orcid_ids
from backend.core.exceptions import SourceError
from backend.schemas.reference import ParsedReference
from backend.schemas.verification import SearchResult, SourceQuery, SourceRecord

_TAG_RE = re.compile(r"<[^>]+>")
_DOI_PREFIX_RE = re.compile(r"^https?://(?:dx\.)?doi\.org/", re.IGNORECASE)
_NON_ALNUM_RE = re.compile(r"[^0-9a-z]+")
# A long title only adds noise to the search.
_MAX_QUERY_CHARS = 500
# `/works` of a prolific researcher is hundreds of kB; the exchange is sent to the browser.
_MAX_STORED_BODY_CHARS = 2000
_UNEXPECTED_FORMAT = "ORCID returned a response in an unexpected format."


class _Model(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


class _Value(_Model):
    value: str | None = None


class _Identifier(_Model):
    path: str | None = None


class _SearchHit(_Model):
    orcid_identifier: _Identifier = Field(alias="orcid-identifier")


class _SearchResponse(_Model):
    # `null` when nothing matched.
    result: list[_SearchHit] | None = None


class _Title(_Model):
    title: _Value | None = None


class _ExternalId(_Model):
    type: str | None = Field(default=None, alias="external-id-type")
    value: str | None = Field(default=None, alias="external-id-value")


class _ExternalIds(_Model):
    external_id: list[_ExternalId] | None = Field(default=None, alias="external-id")


class _WorkSummary(_Model):
    put_code: int = Field(alias="put-code")
    title: _Title | None = None
    external_ids: _ExternalIds | None = Field(default=None, alias="external-ids")


class _Group(_Model):
    work_summary: list[_WorkSummary] | None = Field(default=None, alias="work-summary")


class _WorksResponse(_Model):
    group: list[_Group] | None = None


class _Contributor(_Model):
    contributor_orcid: _Identifier | None = Field(default=None, alias="contributor-orcid")
    credit_name: _Value | None = Field(default=None, alias="credit-name")


class _Contributors(_Model):
    contributor: list[_Contributor] | None = None


class _PublicationDate(_Model):
    year: _Value | None = None
    month: _Value | None = None
    day: _Value | None = None


class _WorkDetail(_Model):
    contributors: _Contributors | None = None
    journal_title: _Value | None = Field(default=None, alias="journal-title")
    publication_date: _PublicationDate | None = Field(default=None, alias="publication-date")


class _TokenResponse(_Model):
    access_token: str


class OrcidSource:
    name = "ORCID"

    def __init__(
        self,
        base_url: str,
        token_url: str,
        timeout_seconds: float,
        min_interval_seconds: float,
        max_results: int,
        title_match_threshold: float,
        client_id: str | None,
        client_secret: str | None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._token_url = token_url
        self._timeout_seconds = timeout_seconds
        self._max_results = max_results
        self._title_match_threshold = title_match_threshold
        self._client_id = client_id
        self._client_secret = client_secret
        self._token: str | None = None
        self._token_lock = asyncio.Lock()
        self._http = RateLimitedHttpClient(
            self.name, timeout_seconds, min_interval_seconds, {"Accept": "application/json"}
        )

    def can_search(self, reference: ParsedReference) -> bool:
        return bool(reference.doi or reference.title)

    async def search(self, reference: ParsedReference) -> SearchResult:
        if reference.doi:
            return await self._search_doi(_bare_doi(reference.doi))
        return await self._search_title(reference.title or "")

    async def _search_doi(self, doi: str) -> SearchResult:
        # `doi-self` matches works that are this DOI; `digital-object-ids` also matches works
        # that merely belong to it (a chapter "part-of" a book).
        profiles, queries = await self._find_profiles(f'doi-self:"{_escape(doi)}"')
        for orcid_id in profiles:
            groups, works_query = await self._works(orcid_id)
            queries.append(works_query)
            summary = next(
                (s for g in groups for s in _summaries(g) if _doi_of(s) == doi.casefold()), None
            )
            if summary is None:
                continue
            detail, detail_query = await self._detail(orcid_id, summary.put_code)
            queries.append(detail_query)
            # Everybody who holds the work is, in practice, one of its authors.
            record = _to_record(summary, detail, orcid_id, profiles)
            return SearchResult(records=[record] if record else [], queries=queries)
        return SearchResult(records=[], queries=queries)

    async def _search_title(self, title: str) -> SearchResult:
        phrase = " ".join(title.split())[:_MAX_QUERY_CHARS]
        profiles, queries = await self._find_profiles(f'work-titles:"{_escape(phrase)}"')
        records: list[SourceRecord] = []
        for orcid_id in profiles:
            groups, works_query = await self._works(orcid_id)
            queries.append(works_query)
            # Only a cheap pre-filter: a profile lists hundreds of works. The matcher decides.
            summary = next(
                (
                    s
                    for g in groups
                    for s in _summaries(g)
                    if _title_similarity(title, _title_of(s)) >= self._title_match_threshold
                ),
                None,
            )
            if summary is None:
                continue
            detail, detail_query = await self._detail(orcid_id, summary.put_code)
            queries.append(detail_query)
            if record := _to_record(summary, detail, orcid_id, [orcid_id]):
                records.append(record)
        return SearchResult(records=records, queries=queries)

    async def _find_profiles(self, query: str) -> tuple[list[str], list[SourceQuery]]:
        exchange = await self._http.get(
            f"{self._base_url}/search/",
            {"q": query, "rows": str(self._max_results)},
            headers=await self._auth_headers(),
        )
        try:
            response = _SearchResponse.model_validate_json(exchange.response_body)
        except ValidationError as exc:
            raise SourceError(_UNEXPECTED_FORMAT) from exc
        ids = bare_orcid_ids([hit.orcid_identifier.path for hit in response.result or []])
        return ids, [exchange]

    async def _works(self, orcid_id: str) -> tuple[list[_Group], SourceQuery]:
        exchange = await self._http.get(
            f"{self._base_url}/{orcid_id}/works",
            {},
            headers=await self._auth_headers(),
            # Large, and a profile is rarely asked for twice.
            cache=False,
        )
        try:
            groups = _WorksResponse.model_validate_json(exchange.response_body).group or []
        except ValidationError as exc:
            raise SourceError(_UNEXPECTED_FORMAT) from exc
        return groups, _truncated(exchange)

    async def _detail(self, orcid_id: str, put_code: int) -> tuple[_WorkDetail, SourceQuery]:
        exchange = await self._http.get(
            f"{self._base_url}/{orcid_id}/work/{put_code}",
            {},
            headers=await self._auth_headers(),
        )
        try:
            return _WorkDetail.model_validate_json(exchange.response_body), exchange
        except ValidationError as exc:
            raise SourceError(_UNEXPECTED_FORMAT) from exc

    async def _auth_headers(self) -> dict[str, str] | None:
        """The bearer token, or None to stay anonymous (no credentials configured)."""
        if not (self._client_id and self._client_secret):
            return None
        async with self._token_lock:
            if self._token is None:
                self._token = await self._fetch_token(self._client_id, self._client_secret)
            return {"Authorization": f"Bearer {self._token}"}

    async def _fetch_token(self, client_id: str, client_secret: str) -> str:
        """A /read-public token; it lives about 20 years, so it is fetched once.

        Not recorded as a query: the exchange is shown to the user and carries the secret.
        """
        try:
            async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                response = await client.post(
                    self._token_url,
                    data={
                        "client_id": client_id,
                        "client_secret": client_secret,
                        "grant_type": "client_credentials",
                        "scope": "/read-public",
                    },
                    headers={"Accept": "application/json", "User-Agent": "reference-check"},
                )
        except httpx.HTTPError as exc:
            raise SourceError(f"{self.name} could not be reached.") from exc
        if response.status_code in (400, 401):
            raise SourceError("ORCID rejected the configured API credentials.")
        if response.is_error:
            raise SourceError(f"{self.name} answered with HTTP {response.status_code}.")
        try:
            return _TokenResponse.model_validate_json(response.text).access_token
        except ValidationError as exc:
            raise SourceError(_UNEXPECTED_FORMAT) from exc


def _to_record(
    summary: _WorkSummary, detail: _WorkDetail, orcid_id: str, profile_ids: list[str]
) -> SourceRecord | None:
    title = _title_of(summary)
    # A record without a title cannot be compared with anything.
    if not title:
        return None
    contributors = (detail.contributors.contributor if detail.contributors else None) or []
    names = [_given_family(c.credit_name) for c in contributors]
    return SourceRecord(
        source=OrcidSource.name,
        url=f"https://orcid.org/{orcid_id}",
        title=title,
        authors=[name for name in names if name],
        published=_published(detail.publication_date),
        doi=_doi_value(summary),
        container=_clean(detail.journal_title.value)
        if detail.journal_title and detail.journal_title.value
        else None,
        author_orcids=bare_orcid_ids(
            [*profile_ids, *(c.contributor_orcid.path for c in contributors if c.contributor_orcid)]
        ),
    )


def _summaries(group: _Group) -> list[_WorkSummary]:
    return group.work_summary or []


def _title_of(summary: _WorkSummary) -> str:
    value = summary.title.title.value if summary.title and summary.title.title else None
    return _clean(value) if value else ""


def _doi_value(summary: _WorkSummary) -> str | None:
    for external_id in (summary.external_ids.external_id if summary.external_ids else None) or []:
        if (external_id.type or "").casefold() == "doi" and external_id.value:
            return _bare_doi(external_id.value)
    return None


def _doi_of(summary: _WorkSummary) -> str | None:
    doi = _doi_value(summary)
    return doi.casefold() if doi else None


def _given_family(name: _Value | None) -> str | None:
    """ORCID credit names are often "Family, Given"; the other sources write "Given Family"."""
    if name is None or not name.value:
        return None
    family, comma, given = name.value.partition(",")
    full = f"{given.strip()} {family.strip()}" if comma else name.value
    return " ".join(full.split()) or None


def _published(date: _PublicationDate | None) -> str | None:
    if date is None or not (date.year and date.year.value):
        return None
    parts = [date.year.value]
    for part in (date.month, date.day):
        if not (part and part.value):
            break
        parts.append(part.value.zfill(2))
    return "-".join(parts)


def _title_similarity(left: str, right: str) -> float:
    return SequenceMatcher(None, _alnum(left), _alnum(right)).ratio()


def _alnum(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    folded = "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()
    return _NON_ALNUM_RE.sub(" ", folded).strip()


def _bare_doi(doi: str) -> str:
    return _DOI_PREFIX_RE.sub("", doi.strip()).rstrip(".,;")


def _escape(text: str) -> str:
    """Escape what would end the quoted phrase of a Lucene query."""
    return text.replace("\\", "\\\\").replace('"', '\\"')


def _truncated(exchange: SourceQuery) -> SourceQuery:
    body = exchange.response_body
    if len(body) <= _MAX_STORED_BODY_CHARS:
        return exchange
    note = f"\n... [truncated, {len(body)} characters in total]"
    return exchange.model_copy(update={"response_body": body[:_MAX_STORED_BODY_CHARS] + note})


def _clean(text: str) -> str:
    """Titles imported from other databases can carry markup (<i>) and HTML entities (&amp;)."""
    return " ".join(html.unescape(_TAG_RE.sub("", text)).split())

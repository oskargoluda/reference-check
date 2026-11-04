"""arXiv API client (https://info.arxiv.org/help/api/index.html, Atom XML responses)."""

import re
import xml.etree.ElementTree as ET

from backend.clients.sources.http import RateLimitedHttpClient
from backend.core.exceptions import SourceError
from backend.schemas.reference import ParsedReference
from backend.schemas.verification import SearchResult, SourceRecord

_ATOM = "{http://www.w3.org/2005/Atom}"
_ARXIV = "{http://arxiv.org/schemas/atom}"
_VERSION_SUFFIX_RE = re.compile(r"v\d+$")
_ABS_PREFIX_RE = re.compile(r"^https?://arxiv\.org/abs/")


class ArxivSource:
    name = "arXiv"

    def __init__(
        self,
        base_url: str,
        timeout_seconds: float,
        min_interval_seconds: float,
        max_results: int,
    ) -> None:
        self._base_url = base_url
        self._max_results = max_results
        self._http = RateLimitedHttpClient(self.name, timeout_seconds, min_interval_seconds)

    def can_search(self, reference: ParsedReference) -> bool:
        # No query on authors + journal: arXiv rarely has a journal reference, so such a search
        # would report works that are on arXiv as missing.
        return bool(reference.arxiv_id or reference.title)

    async def search(self, reference: ParsedReference) -> SearchResult:
        query = await self._http.get(self._base_url, self._build_params(reference))
        return SearchResult(records=_parse_feed(query.response_body), queries=[query])

    def _build_params(self, reference: ParsedReference) -> dict[str, str]:
        params = {"max_results": str(self._max_results)}
        if reference.arxiv_id:
            params["id_list"] = _VERSION_SUFFIX_RE.sub("", reference.arxiv_id)
        elif reference.title:
            params["search_query"] = f'ti:"{_without_quotes(reference.title)}"'
        return params


def _without_quotes(text: str) -> str:
    return " ".join(text.replace('"', " ").split())


def _parse_feed(xml_text: str) -> list[SourceRecord]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise SourceError("arXiv returned a response that is not valid XML.") from exc

    records: list[SourceRecord] = []
    for entry in root.findall(f"{_ATOM}entry"):
        record = _parse_entry(entry)
        if record is not None:
            records.append(record)
    return records


def _parse_entry(entry: ET.Element) -> SourceRecord | None:
    url = _text(entry, f"{_ATOM}id")
    # A bad id_list does not give an empty feed: arXiv returns one "Error" entry instead.
    if not url or "/api/errors" in url:
        return None

    return SourceRecord(
        source=ArxivSource.name,
        url=url,
        title=_text(entry, f"{_ATOM}title") or "",
        authors=[
            name
            for author in entry.findall(f"{_ATOM}author")
            if (name := _text(author, f"{_ATOM}name"))
        ],
        published=_text(entry, f"{_ATOM}published"),
        journal_ref=_text(entry, f"{_ARXIV}journal_ref"),
        arxiv_id=_VERSION_SUFFIX_RE.sub("", _ABS_PREFIX_RE.sub("", url)),
    )


def _text(parent: ET.Element, tag: str) -> str | None:
    element = parent.find(tag)
    if element is None or element.text is None:
        return None
    return " ".join(element.text.split()) or None

"""Reads where a work was published (journal, volume, issue, pages) and separates it from the title.

    APA, AAS       Journal, 12(3), 45-67           ApJ, 697, L58
    IEEE, MLA      Journal, vol. 12, no. 3, pp. 45-67
    Chicago        Journal 12, no. 3 (2020): 45-67
    Vancouver      Journal. 2008;178(1):9-16
    APS, Nature    Journal 12, 345 (2020)          PLoS Med 4(1): e5
    proceedings    In Venue (Vol. 96, pp. 66-77) / In Venue, pp. 589-599

Pure functions, no I/O.
"""

import re
from dataclasses import dataclass

from backend.services.citation_fields import YEAR_PATTERN

_PAGE = r"[A-Za-z]{0,2}\d+[A-Za-z0-9]*(?:\.[a-z]\d+)?"
_PAGES = rf"{_PAGE}(?:\s*[-–—]\s*{_PAGE})?"
_ISSUE = r"\((?P<issue>[^()]{1,20})\)"

_CHICAGO_RE = re.compile(
    rf"^(?P<journal>.+?)\s+(?P<volume>\d+),\s*no\.\s*(?P<issue>[^\s(,]+)\s*"
    rf"\((?:[A-Za-z]+\.?\s+)?(?P<year>{YEAR_PATTERN})\)(?::\s*(?P<pages>{_PAGES}))?"
)
_VANCOUVER_RE = re.compile(
    rf"^(?P<journal>.+?)\.?\s+(?P<year>{YEAR_PATTERN})(?:\s+[A-Z][a-z]{{2}}(?:\s\d{{1,2}})?)?;"
    rf"\s*(?P<volume>\d+)?(?:\s*{_ISSUE})?(?::\s*(?P<pages>{_PAGES}))?"
)
_APA_RE = re.compile(
    rf"^(?P<journal>[^\d]+?),\s*(?P<volume>\d+)(?:\s*{_ISSUE})?(?:,\s*(?P<pages>{_PAGES}))?"
    r"(?:[.,]\s.*|\.)?$"
)
_APS_RE = re.compile(
    rf"^(?P<journal>[^\d]+?)\s+(?P<volume>\d+)(?:\s*{_ISSUE})?\s*[,:]\s*(?P<pages>{_PAGES})"
    rf"(?:\s*\((?P<year>{YEAR_PATTERN})\))?(?:[.,]\s.*|\.)?$"
)
_PATTERNS = (_CHICAGO_RE, _VANCOUVER_RE, _APA_RE, _APS_RE)
_JOURNAL_COMMA_VOLUME_RE = re.compile(rf"^(?P<journal>[^\d]+?),\s*(?P<volume>\d+)(?:\s*{_ISSUE})?$")
_VOL_NO_PP_KEYWORD_RE = re.compile(r"\b(?:vol|no|pp|art)\.\s*\S", re.IGNORECASE)
_FIRST_VOL_NO_PP_KEYWORD_RE = re.compile(r"[,(]\s*(?:vol|no|pp?|art)\.", re.IGNORECASE)
_VOLUME_RE = re.compile(r"\bvol\.\s*(?P<value>[\w-]+)", re.IGNORECASE)
_NUMBER_RE = re.compile(r"\bno\.\s*(?P<value>[\w-]+)", re.IGNORECASE)
_PAGES_RE = re.compile(rf"\b(?:pp?|art)\.\s*(?:no\.\s*)?(?P<value>{_PAGES})", re.IGNORECASE)
_YEAR_RE = re.compile(rf"\b{YEAR_PATTERN}\b")
_IN_VENUE_RE = re.compile(r"^in:?\s+", re.IGNORECASE)
_SENTENCE_BOUNDARY_RE = re.compile(r"(?<=[.?!])\s+(?=[^\sa-z])")
_SENTENCE_END_IN_JOURNAL_RE = re.compile(r"(?:\b[a-z][\w-]{3,}|\b\w{8,})[.?!]\s|[?!]\s")


@dataclass
class Source:
    journal: str
    volume: str | None = None
    issue: str | None = None
    pages: str | None = None
    year: str | None = None
    proceedings: bool = False


def parse_source(text: str) -> Source | None:
    """The publication details of `text`, or None when it does not look like a source."""
    text = text.strip().rstrip(".").strip()
    proceedings = bool(_IN_VENUE_RE.match(text))
    text = _IN_VENUE_RE.sub("", text)
    candidates: list[Source | None] = (
        [_parse_keywords(text)] if _VOL_NO_PP_KEYWORD_RE.search(text) else []
    )
    candidates += [_from_match(pattern.match(text)) for pattern in _PATTERNS]
    for source in candidates:
        if source is not None and _is_complete(source):
            source.proceedings = proceedings
            return _with_article_number_as_pages(source)
    return None


def split_title_and_source(rest: str, allow_no_title: bool) -> tuple[str | None, Source | None]:
    """(title, source) of the text after the authors and the year.

    The title ends at the first sentence boundary after which the rest reads as a source. When no
    such boundary exists, the first sentence is the title and what follows it (publisher, web site,
    report series) is left in the raw text only.
    """
    rest = rest.strip()
    for match in _SENTENCE_BOUNDARY_RE.finditer(rest):
        source = parse_source(rest[match.end() :])
        if source is not None and not _SENTENCE_END_IN_JOURNAL_RE.search(source.journal + " "):
            return _clean_title(rest[: match.start()]), source
    if allow_no_title and (source := parse_source(rest)) is not None:
        return None, source
    first = _SENTENCE_BOUNDARY_RE.search(rest)
    title = _clean_title(rest if first is None else rest[: first.start()])
    return title or None, None


def _from_match(match: re.Match[str] | None) -> Source | None:
    if match is None:
        return None
    groups = match.groupdict()
    return Source(
        journal=_clean_journal(groups["journal"]),
        volume=groups.get("volume"),
        issue=groups.get("issue"),
        pages=_clean_pages(groups.get("pages")),
        year=groups.get("year"),
    )


def _with_article_number_as_pages(source: Source) -> Source:
    looks_like_article_number = bool(source.volume and len(source.volume) > 4)
    if looks_like_article_number and not source.pages:
        source.volume, source.pages = None, source.volume
    return source


def _is_complete(source: Source) -> bool:
    if not source.journal or not (source.volume or source.pages):
        return False
    return not _is_publisher_and_year(source)


def _is_publisher_and_year(source: Source) -> bool:
    volume_is_a_year = bool(source.volume and _YEAR_RE.fullmatch(source.volume))
    return volume_is_a_year and not (source.pages or source.issue)


def _parse_keywords(text: str) -> Source:
    start = _FIRST_VOL_NO_PP_KEYWORD_RE.search(text)
    journal = text[: start.start()] if start else ""
    volume = _VOLUME_RE.search(text)
    number = _NUMBER_RE.search(text)
    pages = _PAGES_RE.search(text)
    years = _YEAR_RE.findall(text)
    source = Source(
        journal=_clean_journal(journal),
        volume=volume["value"] if volume else None,
        issue=number["value"] if number else None,
        pages=_clean_pages(pages["value"]) if pages else None,
        year=years[-1] if years else None,
    )
    volume_without_keyword = _JOURNAL_COMMA_VOLUME_RE.match(source.journal)
    if not source.volume and (match := volume_without_keyword):
        source.journal = _clean_journal(match["journal"])
        source.volume = match["volume"]
        source.issue = source.issue or match["issue"]
    return source


def _clean_journal(journal: str) -> str:
    return journal.strip().strip(",.:;").strip()


def _clean_pages(pages: str | None) -> str | None:
    return re.sub(r"\s*([-–—])\s*", r"\1", pages) if pages else None


def _clean_title(title: str) -> str:
    return title.strip().rstrip(".").strip()

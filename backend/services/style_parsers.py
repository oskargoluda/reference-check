"""Parses one reference in any of the common citation styles into fields.

An entry is read in three steps:

1. identifiers (DOI, arXiv id, URL) are taken out (`citation_fields`);
2. the author list and the year are found by the first layout that fits:
       Authors (2020). Rest                    APA, Harvard, PLOS, Elsevier
       Authors. 2020. Rest / Authors 2020, Rest  Chicago author-date, AAS, A&A, ApJ
       Authors, "Title," Rest                   IEEE, MLA, Chicago notes-bibliography
       Authors. Rest                            Vancouver, AMA, ACM, CVPR, APS, Nature
3. the rest is split into the title and the source (journal, volume, issue, pages), see
   `source_parsing`.

Whatever cannot be read stays empty; the entry is never rejected, because the raw text is still
useful for searching. Pure functions, no I/O.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass

from backend.schemas.reference import Author, ParsedReference, ReferenceType
from backend.services import citation_fields
from backend.services.author_parsing import parse_authors, parse_organisation
from backend.services.citation_fields import YEAR_PATTERN
from backend.services.source_parsing import Source, parse_source, split_title_and_source

_PAREN_YEAR_RE = re.compile(
    rf"^(?P<authors>.+?)\s*\((?P<year>{YEAR_PATTERN}|n\.\s?d\.)(?:,[^)]*)?\)[.:,]?\s*(?P<rest>.*)$"
)
_BARE_YEAR_RE = re.compile(
    rf"^(?P<authors>.+?)[.,]\s+(?P<year>{YEAR_PATTERN})[.,](?:\s+|$)(?P<rest>.*)$"
)
_QUOTED_TITLE_RE = re.compile(
    r"^(?P<authors>[^\"“”]+?)[,.:]?\s*[\"“](?P<title>[^\"“”]+?)[,.]?[\"”]\s*[,.]?\s*(?P<rest>.*)$"
)
_SENTENCE_END_RE = re.compile(r"\.\s+")
_FULL_STOP_WITHOUT_SPACE_RE = re.compile(
    r"(?:(?<=[a-z]{3})|(?<=\d{4}))\.(?=[A-Z][a-z]|[A-Z]{2,}\b)"
)
_ARXIV_VENUE_RE = re.compile(r"^arxiv\b", re.IGNORECASE)
_NO_DATE_RE = re.compile(r"\(n\.\s?d\.\)")


@dataclass
class _Layout:
    authors: list[Author]
    et_al: bool
    year: str | None
    title: str | None
    source: Source | None


def parse_entry(entry: str) -> ParsedReference:
    """Read every field this module recognises from the text of one reference."""
    raw = " ".join(entry.split())
    text = citation_fields.strip_back_references(raw)
    reference = ParsedReference(
        raw_text=raw,
        doi=citation_fields.find_doi(text),
        arxiv_id=citation_fields.find_arxiv_id(text),
        url=citation_fields.find_url(text),
    )
    core = _FULL_STOP_WITHOUT_SPACE_RE.sub(". ", citation_fields.strip_identifiers(text))

    layout = _read_layout(core)
    if layout is None:
        years = citation_fields.find_years(text)
        reference.year = years[0] if years else None
        reference.type = _type_of(reference, None)
        return reference

    reference.authors = layout.authors
    reference.et_al = layout.et_al
    reference.year = layout.year
    reference.title = layout.title or None
    source = layout.source
    if source is not None:
        if source.proceedings:
            reference.book = source.journal
            reference.pages = source.pages
        else:
            reference.journal = source.journal
            reference.page = source.pages
        reference.volume = source.volume
        reference.issue = source.issue
        reference.year = reference.year or source.year
    _move_arxiv_venue_from_title_to_journal(reference)
    if reference.year is None and not _NO_DATE_RE.search(core):
        years = citation_fields.find_years(core)
        reference.year = years[-1] if years else None
    reference.type = _type_of(reference, source)
    return reference


def _read_layout(core: str) -> _Layout | None:
    readers: list[Callable[[str], _Layout | None]] = [
        _read_paren_year,
        _read_bare_year,
        _read_quoted_title,
        _read_leading_authors,
    ]
    for reader in readers:
        layout = reader(core)
        if layout is not None:
            return layout
    return None


def _read_paren_year(core: str) -> _Layout | None:
    match = _PAREN_YEAR_RE.match(core)
    if not match:
        return None
    parsed = parse_authors(match["authors"])
    if parsed is not None:
        authors, et_al = parsed
    else:
        organisation = parse_organisation(match["authors"])
        if organisation is None:
            return None
        authors, et_al = organisation, False
    year = None if match["year"].startswith("n") else match["year"]
    return _with_title_and_source(authors, et_al, year, match["rest"], allow_no_title=True)


def _read_bare_year(core: str) -> _Layout | None:
    match = _BARE_YEAR_RE.match(core)
    if not match:
        return None
    parsed = _parse_authors_ending_at_full_stop(match["authors"])
    if parsed is None:
        return None
    return _with_title_and_source(*parsed, match["year"], match["rest"], allow_no_title=True)


def _read_quoted_title(core: str) -> _Layout | None:
    match = _QUOTED_TITLE_RE.match(core)
    if not match:
        return None
    parsed = parse_authors(match["authors"])
    if parsed is None:
        return None
    return _Layout(*parsed, None, match["title"].strip(), parse_source(match["rest"]))


def _read_leading_authors(core: str) -> _Layout | None:
    """Authors end at the last ". " (or ", " before a journal) that leaves a valid author list."""
    best: tuple[int, tuple[list[Author], bool]] | None = None
    for match in _SENTENCE_END_RE.finditer(core):
        parsed = _parse_authors_ending_at_full_stop(core[: match.start()])
        if parsed is not None:
            best = (match.end(), parsed)
    if best is not None:
        return _with_title_and_source(*best[1], None, core[best[0] :], allow_no_title=False)

    for match in reversed(list(re.finditer(r",\s+", core))):
        parsed = parse_authors(core[: match.start()])
        source = parse_source(core[match.end() :]) if parsed else None
        if parsed is not None and source is not None:
            return _Layout(*parsed, source.year, None, source)
    return None


def _parse_authors_ending_at_full_stop(text: str) -> tuple[list[Author], bool] | None:
    with_initial_full_stop = f"{text}."
    return parse_authors(with_initial_full_stop) or parse_authors(text)


def _move_arxiv_venue_from_title_to_journal(reference: ParsedReference) -> None:
    if reference.title and _ARXIV_VENUE_RE.match(reference.title) and reference.journal is None:
        reference.journal, reference.title = reference.title, None


def _with_title_and_source(
    authors: list[Author], et_al: bool, year: str | None, rest: str, allow_no_title: bool
) -> _Layout:
    title, source = split_title_and_source(rest.strip(), allow_no_title)
    return _Layout(authors, et_al, year, title, source)


def _type_of(reference: ParsedReference, source: Source | None) -> ReferenceType:
    if source is not None and source.proceedings:
        return ReferenceType.PROCEEDINGS
    if reference.arxiv_id and (reference.journal is None or "arxiv" in reference.journal.lower()):
        return ReferenceType.ARXIV
    if reference.journal and (reference.volume or reference.page):
        return ReferenceType.JOURNAL
    if reference.url:
        return ReferenceType.WEB
    return ReferenceType.UNPARSED

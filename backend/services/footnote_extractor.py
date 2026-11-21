"""Reads the references of a paper that cites in footnotes instead of a References section.

Footnotes are told apart from the body by their place and size: on each page they are the block of
lines at the bottom set in a smaller font than the body text, which leaves out page numbers and
figure captions. A footnote starts with its number; numbering runs on across pages and may start
again from 1 on a new page (a new chapter).

Only footnotes that read as full citations are kept: "Ibid.", short notes ("Smith, Title, 23."),
comments and exact repeats are left out. Heuristics only, no LLM, no I/O.
"""

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

from backend.schemas.document import ParsedDocument, TextLine
from backend.schemas.reference import ParsedReference
from backend.services import citation_fields, style_parsers

_MAX_SIZE_RATIO = 0.9
_MIN_CHARACTER_SHARE_OF_TEXT_SIZE = 0.15
_MAX_NUMBER_JUMP = 10
_MARKER_RE = re.compile(r"^(?P<number>\d{1,4})[.)]?\s+(?=\S)")
_PAGE_NUMBER_RE = re.compile(r"^(?:page\s+)?\d{1,4}$", re.IGNORECASE)
_REPEAT_RE = re.compile(
    r"^(?:ibid|ibidem|id|op\.?\s*cit|loc\.?\s*cit|tamże|tamze|dz\.\s*cyt)\b\.?", re.IGNORECASE
)


@dataclass
class FootnoteReferences:
    references: list[ParsedReference]
    skipped: int


class FootnoteExtractor:
    def extract(self, document: ParsedDocument) -> FootnoteReferences:
        """The citations found in the footnotes of the document, in order."""
        text_sizes = _text_sizes(document)
        footnotes: list[list[str]] = []
        expected = 1
        for page in document.pages:
            first_on_page = True
            for line in _footnote_zone(page.lines, text_sizes):
                text = _clean(line.text)
                match = _MARKER_RE.match(text)
                if match and _starts_footnote(int(match["number"]), expected, first_on_page):
                    footnotes.append([text[match.end() :]])
                    expected = int(match["number"]) + 1
                    first_on_page = False
                elif not first_on_page:
                    footnotes[-1].append(text)
        return _citations([citation_fields.join_lines(lines) for lines in footnotes])


def _starts_footnote(number: int, expected: int, first_on_page: bool) -> bool:
    """Only the expected number starts a footnote inside a page, so "1 in 5 children" does not.

    At the top of a page's footnotes the numbering may also start again (a new chapter) or jump
    ahead (footnotes of an earlier page were not recognised).
    """
    if number == expected:
        return True
    return first_on_page and (number == 1 or expected < number <= expected + _MAX_NUMBER_JUMP)


def _text_sizes(document: ParsedDocument) -> set[float]:
    sizes: Counter[float] = Counter()
    for page in document.pages:
        for line in page.lines:
            sizes[line.font_size] += len(line.text.strip())
    total = sum(sizes.values())
    return {
        size for size, count in sizes.items() if count >= total * _MIN_CHARACTER_SHARE_OF_TEXT_SIZE
    }


def _footnote_zone(lines: list[TextLine], text_sizes: set[float]) -> list[TextLine]:
    """The small-print lines at the bottom of a page, top to bottom; empty when there are none.

    The block counts as footnotes only when larger body text (one of the document's main text
    sizes) stands above it; a figure caption or a heading in between ends the block but does not
    prove it, so the search goes on above them.
    """
    zone: list[TextLine] = []
    closed = False
    bottom_up = sorted(enumerate(lines), key=lambda item: (item[1].y, -item[0]))
    for _, line in bottom_up:
        if not zone and _PAGE_NUMBER_RE.match(line.text.strip()):
            continue
        if not zone or line.font_size <= zone[0].font_size / _MAX_SIZE_RATIO:
            if not closed:
                zone.append(line)
        elif line.font_size in text_sizes:
            return zone[::-1]
        else:
            closed = True
    return []


def _clean(text: str) -> str:
    return citation_fields.repair_text(unicodedata.normalize("NFKC", text)).strip()


def _citations(footnotes: list[str]) -> FootnoteReferences:
    references: list[ParsedReference] = []
    seen: set[str] = set()
    for footnote in footnotes:
        key = " ".join(footnote.casefold().split())
        if _REPEAT_RE.match(footnote) or key in seen:
            continue
        reference = style_parsers.parse_entry(footnote)
        if _is_citation(reference):
            seen.add(key)
            references.append(reference)
    return FootnoteReferences(references=references, skipped=len(footnotes) - len(references))


def _is_citation(reference: ParsedReference) -> bool:
    """A full citation names the work: an identifier, a journal, or authors, year and title."""
    if reference.doi or reference.arxiv_id or reference.url or reference.journal or reference.book:
        return True
    return bool(reference.authors and reference.year and (reference.title or reference.publisher))

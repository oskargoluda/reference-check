"""Finds the references section in the paper text and splits it into individual entries.

Heuristics only, no LLM. MNRAS-style lists ("Smith J., 2020, MNRAS, 464, L36") are split and parsed
into fields by `mnras_parser`. Other layouts are split ("[1] ...", "1. ..." / "1) ...", author-year
"Smith, J., Doe, A. (2020) ...", "A. Smith, B. Doe, ..." and Vancouver "Smith A, Doe B, ...") and
parsed by `style_parsers`. Text from two-column PDFs can come out interleaved; that is a known
limitation of plain text extraction. Papers without such a section are handled by
`footnote_extractor`.
"""

import re

from backend.core.exceptions import ReferencesNotFoundError
from backend.schemas.reference import ExtractedReferences, ParsedReference, Reference
from backend.services import citation_fields, mnras_parser, style_parsers

_HEADING_PREFIX = r"^(?:(?:\d+|[IVXL]+)\.?\s*)?"
_HEADING_RE = re.compile(
    rf"{_HEADING_PREFIX}"
    r"(?:references(?: and notes| cited)?|reference list|bibliography|literature cited|works cited"
    r"|bibliografia|literatura(?: cytowana)?|piśmiennictwo)"
    r"\s*:?$",
    re.IGNORECASE,
)
_FALLBACK_HEADING_RE = re.compile(
    rf"{_HEADING_PREFIX}(?:notes|endnotes|sources|przypisy|źródła)\s*:?$", re.IGNORECASE
)
_SECTION_AFTER_REFERENCES_RE = re.compile(
    r"^(?:appendix|appendices|supplementary (?:material|information)|załącznik|załączniki|aneks)\b",
    re.IGNORECASE,
)
_PAGE_NUMBER_RE = re.compile(r"^\d{1,4}$")
_BRACKET_MARKER_RE = re.compile(r"^\[(\d+)\]\s*")
_NUMBER_MARKER_RE = re.compile(r"^(\d+)[.)](?:\s+|$)")
_PARTICLE = r"(?:(?:de|del|der|den|di|da|du|le|la|van|von|ten|ter)\s)*"
_SURNAME_COMMA_INITIALS_START = (
    rf"^{_PARTICLE}[A-ZÀ-ÖØ-Þ][\w'’\-]+(?:\s[\w'’\-]+)*,\s+(?:[A-Z]\.\s?-?)+"
)
_INITIALS_SURNAME_COMMA_START = rf"^(?:[A-Z]\.\s?-?){{1,3}}\s?{_PARTICLE}[A-ZÀ-ÖØ-Þ][\w'’\-]+,"
_VANCOUVER_SURNAME_INITIALS_START = r"^[A-ZÀ-ÖØ-Þ][\w'’\-]+\s[A-Z]{1,3}[,.]\s"
_AUTHOR_START_RE = re.compile(
    f"{_SURNAME_COMMA_INITIALS_START}|{_INITIALS_SURNAME_COMMA_START}"
    f"|{_VANCOUVER_SURNAME_INITIALS_START}"
)
_YEAR_RE = re.compile(r"\b(?:19|20)\d{2}[a-z]?\b")


class ReferenceExtractor:
    def extract(self, text: str) -> ExtractedReferences:
        """Return each reference found in the references section, parsed where possible."""
        text = citation_fields.repair_text(mnras_parser.normalize(text))
        lines = [line.strip() for line in text.splitlines()]
        section = _drop_page_numbers(self._find_section(lines))

        issues: list[str] = []
        if sum(1 for line in section if mnras_parser.is_entry_start(line)) >= 2:
            parsed = [
                mnras_parser.parse_entry(e) for e in mnras_parser.split_entries("\n".join(section))
            ]
            issues = mnras_parser.cross_checks(parsed)
            parsed = [_with_identifiers(reference) for reference in parsed]
        else:
            parsed = [style_parsers.parse_entry(entry) for entry in self._split_section(section)]

        if not parsed:
            raise ReferencesNotFoundError("The references section is empty.")
        references = [
            Reference(index=i, **reference.model_dump())
            for i, reference in enumerate(parsed, start=1)
        ]
        return ExtractedReferences(references=references, issues=issues)

    def _find_section(self, lines: list[str]) -> list[str]:
        heading_indexes = [i for i, line in enumerate(lines) if _HEADING_RE.match(line)] or [
            i for i, line in enumerate(lines) if _FALLBACK_HEADING_RE.match(line)
        ]
        if not heading_indexes:
            raise ReferencesNotFoundError("No References section was found in the document.")

        heading_after_table_of_contents = heading_indexes[-1]
        section: list[str] = []
        for line in lines[heading_after_table_of_contents + 1 :]:
            if _SECTION_AFTER_REFERENCES_RE.match(line):
                break
            section.append(line)
        return section

    def _split_section(self, lines: list[str]) -> list[str]:
        return (
            self._split_numbered(lines, _BRACKET_MARKER_RE)
            or self._split_numbered(lines, _NUMBER_MARKER_RE)
            or self._split_author_year(lines)
            or self._split_unknown_layout(lines)
        )

    def _split_numbered(self, lines: list[str], marker: re.Pattern[str]) -> list[str]:
        entries: list[list[str]] = []
        expected = 1
        for line in lines:
            match = marker.match(line)
            if match and int(match.group(1)) == expected:
                entries.append([line[match.end() :]])
                expected += 1
            elif entries and line:
                entries[-1].append(line)

        if len(entries) < 2:
            return []
        return [citation_fields.join_lines(entry) for entry in entries]

    def _split_author_year(self, lines: list[str]) -> list[str]:
        if sum(1 for line in lines if _AUTHOR_START_RE.match(line)) < 2:
            return []

        entries: list[list[str]] = []
        for line in lines:
            if not line:
                continue
            starts_new_entry = bool(
                entries and _AUTHOR_START_RE.match(line) and _YEAR_RE.search(" ".join(entries[-1]))
            )
            if starts_new_entry or not entries:
                entries.append([line])
            else:
                entries[-1].append(line)
        return [citation_fields.join_lines(entry) for entry in entries]

    def _split_unknown_layout(self, lines: list[str]) -> list[str]:
        """Last resort: blank-line separated paragraphs, or one entry per line."""
        paragraphs: list[list[str]] = [[]]
        for line in lines:
            if line:
                paragraphs[-1].append(line)
            elif paragraphs[-1]:
                paragraphs.append([])

        paragraphs = [paragraph for paragraph in paragraphs if paragraph]
        if len(paragraphs) > 1:
            return [citation_fields.join_lines(paragraph) for paragraph in paragraphs]
        return [line for line in lines if line]


def _drop_page_numbers(lines: list[str]) -> list[str]:
    kept: list[str] = []
    for line in lines:
        ends_wrapped_entry = bool(kept and kept[-1].endswith(","))
        if _PAGE_NUMBER_RE.match(line) and not ends_wrapped_entry:
            continue
        kept.append(line)
    return kept


def _with_identifiers(reference: ParsedReference) -> ParsedReference:
    """An MNRAS entry may still end with a DOI or a URL that its own parser does not read."""
    updates = {
        "doi": reference.doi or citation_fields.find_doi(reference.raw_text),
        "arxiv_id": reference.arxiv_id or citation_fields.find_arxiv_id(reference.raw_text),
        "url": reference.url or citation_fields.find_url(reference.raw_text),
    }
    return reference.model_copy(update=updates)

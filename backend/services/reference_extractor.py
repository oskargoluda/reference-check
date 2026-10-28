"""Finds the references section in the paper text and splits it into individual entries.

Heuristics only, no LLM. Supported layouts: "[1] ...", "1. ..." / "1) ..." and author-year
("Smith, J., Doe, A. (2020) ..."). Text from two-column PDFs can come out interleaved; that is a
known limitation of plain text extraction.
"""

import re

from backend.core.exceptions import ReferencesNotFoundError

_HEADING_RE = re.compile(
    r"^(?:(?:\d+|[IVXL]+)\.?\s*)?"
    r"(?:references|bibliography|literature cited|works cited"
    r"|bibliografia|literatura|piśmiennictwo)"
    r"\s*:?$",
    re.IGNORECASE,
)
# A section that follows the references and must not be treated as part of them.
_SECTION_END_RE = re.compile(
    r"^(?:appendix|appendices|supplementary (?:material|information)|załącznik|załączniki|aneks)\b",
    re.IGNORECASE,
)
_PAGE_NUMBER_RE = re.compile(r"^\d{1,4}$")
_BRACKET_MARKER_RE = re.compile(r"^\[(\d+)\]\s*")
_NUMBER_MARKER_RE = re.compile(r"^(\d+)[.)](?:\s+|$)")
_AUTHOR_START_RE = re.compile(r"^[A-ZÀ-ÖØ-Þ][\w'’\-]+(?:\s[\w'’\-]+)*,\s+(?:[A-Z]\.\s?-?)+")
_YEAR_RE = re.compile(r"\b(?:19|20)\d{2}[a-z]?\b")


class ReferenceExtractor:
    def extract(self, text: str) -> list[str]:
        """Return the raw text of each reference found in the references section."""
        lines = [line.strip() for line in text.splitlines()]
        section = [line for line in self._find_section(lines) if not _PAGE_NUMBER_RE.match(line)]

        entries = self._split_section(section)
        if not entries:
            raise ReferencesNotFoundError("The references section is empty.")
        return entries

    def _find_section(self, lines: list[str]) -> list[str]:
        # Last match, because a table of contents also contains the heading.
        heading_indexes = [i for i, line in enumerate(lines) if _HEADING_RE.match(line)]
        if not heading_indexes:
            raise ReferencesNotFoundError("No References section was found in the document.")

        section: list[str] = []
        for line in lines[heading_indexes[-1] + 1 :]:
            if _SECTION_END_RE.match(line):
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
        # Accept only the expected next number, so a stray "2019." inside an entry is ignored.
        entries: list[list[str]] = []
        expected = 1
        for line in lines:
            match = marker.match(line)
            if match and int(match.group(1)) == expected:
                entries.append([line[match.end() :]])
                expected += 1
            elif entries and line:
                entries[-1].append(line)

        # A single "match" is more likely a coincidence than a numbered list.
        if len(entries) < 2:
            return []
        return [_join_lines(entry) for entry in entries]

    def _split_author_year(self, lines: list[str]) -> list[str]:
        if sum(1 for line in lines if _AUTHOR_START_RE.match(line)) < 2:
            return []

        entries: list[list[str]] = []
        for line in lines:
            if not line:
                continue
            # The year check keeps wrapped author lists from being cut into separate entries.
            starts_new_entry = bool(
                entries and _AUTHOR_START_RE.match(line) and _YEAR_RE.search(" ".join(entries[-1]))
            )
            if starts_new_entry or not entries:
                entries.append([line])
            else:
                entries[-1].append(line)
        return [_join_lines(entry) for entry in entries]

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
            return [_join_lines(paragraph) for paragraph in paragraphs]
        return [line for line in lines if line]


def _join_lines(lines: list[str]) -> str:
    """Join wrapped lines into one string, repairing words hyphenated at a line break."""
    result = ""
    for line in lines:
        if not result:
            result = line
        elif result.endswith("-") and line[:1].islower():
            result = result[:-1] + line
        else:
            result = f"{result} {line}"
    return " ".join(result.split())

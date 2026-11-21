"""Fields that can be read from a reference in any citation style: DOI, arXiv id, URL, year.

Pure functions, no I/O. They run on every entry, also on the ones no style parser recognises, so a
DOI is never lost just because the rest of the entry has an unusual layout.
"""

import re
import unicodedata

_DOI_RE = re.compile(
    r"(?:https?://(?:dx\.)?doi\.org/|\bdoi:\s*|\b)(?P<doi>10\.\d{4,9}/[^\s\"<>]+)", re.IGNORECASE
)
_ARXIV_RE = re.compile(
    r"(?:\barXiv:\s*|arxiv\.org/abs/|10\.48550/arXiv\.)"
    r"(?P<id>\d{4}\.\d{4,5}(?:v\d+)?|[a-z\-]+(?:\.[A-Z]{2})?/\d{7}(?:v\d+)?)",
    re.IGNORECASE,
)
_URL_RE = re.compile(r"https?://[^\s<>\"]+", re.IGNORECASE)
_BROKEN_SCHEME_RE = re.compile(r"\b(https?):\s+//", re.IGNORECASE)
_SPACING_ACCENTS = str.maketrans({"ˇ": "\u030c", "ˆ": "\u0302", "˚": "\u030a", "˘": "\u0306"})
_SPACE_BEFORE_ACCENT_RE = re.compile(r"(?<=\w)\s+(?=[\u0300-\u036f])")
_DOTLESS_I_UNDER_ACCENT_RE = re.compile(r"ı(?=[\u0300-\u036f])")
_ACCENT_BEFORE_LETTER_RE = re.compile(r"([\u0300-\u036f])\s?(\w)")
_DOI_HOST_RE = re.compile(r"^https?://(?:dx\.)?doi\.org/", re.IGNORECASE)
YEAR_PATTERN = r"(?:1[5-9]|20)\d{2}[a-z]?"
_YEAR_RE = re.compile(rf"(?<![\d/.])(?P<year>{YEAR_PATTERN})\b(?![\d/])")
_TRAILING_PUNCTUATION = ".,;:"
_BACK_REFERENCES_RE = re.compile(
    rf"(?P<end>(?:\b{YEAR_PATTERN}|\])\.)\s+\d{{1,3}}(?:\s*,\s*\d{{1,3}})*$"
)
_ACCESS_NOTE_RE = re.compile(
    r"\[(?:online|cited|accessed)[^\]]*\]"
    r"|\b(?:retrieved|accessed|last accessed|cited)\b[^.]*?(?:\d{4})(?:,?\s*from\b)?"
    r"|\bavailable (?:at|from|online)\b:?",
    re.IGNORECASE,
)


def repair_text(text: str) -> str:
    """Undo damage done by PDF text extraction: detached accents and URLs split after "https:".

    Expects NFKC-normalised text, in which a spacing accent has become a space and a combining mark.
    """
    text = _SPACE_BEFORE_ACCENT_RE.sub("", text.translate(_SPACING_ACCENTS))
    text = _ACCENT_BEFORE_LETTER_RE.sub(r"\2\1", text)
    text = _DOTLESS_I_UNDER_ACCENT_RE.sub("i", text)
    return _BROKEN_SCHEME_RE.sub(r"\1://", unicodedata.normalize("NFC", text))


def find_doi(text: str) -> str | None:
    match = _DOI_RE.search(text)
    return _clean_identifier(match["doi"]) if match else None


def find_arxiv_id(text: str) -> str | None:
    match = _ARXIV_RE.search(text)
    return _clean_identifier(match["id"]) if match else None


def find_url(text: str) -> str | None:
    """The first URL that is not a DOI link (the DOI has a field of its own)."""
    for match in _URL_RE.finditer(text):
        if not _DOI_HOST_RE.match(match.group()):
            return _clean_identifier(match.group())
    return None


def find_years(text: str) -> list[str]:
    """Publication-year candidates, in order, ignoring identifiers and access dates."""
    return [match["year"] for match in _YEAR_RE.finditer(strip_identifiers(text))]


def strip_identifiers(text: str) -> str:
    """The entry without DOIs, URLs, arXiv ids and access notes, which confuse field parsing."""
    for pattern in (_URL_RE, _DOI_RE, _ARXIV_RE, _ACCESS_NOTE_RE):
        text = pattern.sub(" ", text)
    text = re.sub(r"\(\s*\)|\[\s*\]", " ", text)
    text = " ".join(text.split())
    return re.sub(r"(?:\s*[,;:]\s*)+$", "", re.sub(r"\s+([.,;:])", r"\1", text)).strip()


def strip_back_references(text: str) -> str:
    return _BACK_REFERENCES_RE.sub(r"\g<end>", text)


def join_lines(lines: list[str]) -> str:
    """Join wrapped lines into one string, repairing words hyphenated at a line break.

    A hyphen inside a URL or DOI is part of it ("obesity-" + "child.htm"), so it is kept and the
    two halves are glued without a space; a URL broken after "/" is glued the same way.
    """
    result = ""
    for line in lines:
        if not result:
            result = line
            continue
        last_token = result.rsplit(" ", 1)[-1]
        in_identifier = "/" in last_token and not line[:1].isupper()
        if in_identifier and result.endswith(("-", "/", "_", ".")) and _looks_like_identifier(line):
            result += line
        elif result.endswith("-") and line[:1].islower():
            result = result[:-1] + line
        else:
            result = f"{result} {line}"
    return " ".join(result.split())


def _looks_like_identifier(line: str) -> bool:
    first_token = line.split(" ", 1)[0]
    return bool(re.fullmatch(r"[\w\-./%?=&#~:+()]+", first_token))


def _clean_identifier(identifier: str) -> str:
    identifier = identifier.rstrip(_TRAILING_PUNCTUATION)
    while _ends_with_unopened_bracket(identifier):
        identifier = identifier[:-1].rstrip(_TRAILING_PUNCTUATION)
    return identifier


def _ends_with_unopened_bracket(identifier: str) -> bool:
    return identifier.endswith(")") and identifier.count(")") > identifier.count("(")

"""
MNRAS-style (Monthly Notices of the Royal Astronomical Society) reference parser.

General entry layout (MNRAS does NOT give article titles!):

    Authors, Year, Journal, Volume, Page
    Askar A., Szkudlarek M., ..., Bulik T., 2017, MNRAS, 464, L36

Supported variants (checked against the reference list of Hypki et al. 2022):
    journal      - Authors, Year, Journal, Volume, Page/ID
    arxiv        - Authors, Year, arXiv e-prints, p. arXiv:XXXX.XXXXX
    in_press     - Authors, Year, Journal            (no volume and page)
    proceedings  - Authors, Year, in Editors, eds, Title Vol. N of Series, Chapter title. p(p) X
    book         - Authors, Year, Title. p. X        (no editors/publisher)
    unparsed     - anything else -> to be checked manually
"""

import re
import unicodedata
from collections import defaultdict

from backend.schemas.reference import Author, ParsedReference, ReferenceType

_SURNAME = (
    r"(?:(?:de|van|der|den|di|da|du|le|la|von|del)\s)*"
    r"[^\W\d_][\w'’\-]*(?:\s[^\W\d_][\w'’\-]*)*"
)
_INITIALS = r"(?:[A-Z][a-z]?\.(?:\s|-)?)+"

_AUTHOR_RE = re.compile(rf"^(?P<surname>{_SURNAME}?)\s(?P<initials>{_INITIALS})(?P<extra>.*)$")

_ENTRY_START_RE = re.compile(rf"^{_SURNAME}\s{_INITIALS}\s*,")

_SPLIT_RE = re.compile(
    r"^(?P<authors>.+?),\s*(?P<year>(?:1[89]|20)\d{2}[a-z]?)(?:,\s*(?P<rest>.*))?$", re.S
)

_JOURNAL_RE = re.compile(
    r"^(?P<journal>[^,]+?),\s*(?P<volume>\d+),\s*(?P<page>[A-Za-z]{0,2}\d+(?:[–-]\d+)?)$"
)
_ARXIV_RE = re.compile(
    r"^arXiv e-prints,\s*p\.\s*arXiv:(?P<arxiv_id>\d{4}\.\d{4,5}(?:v\d+)?)$", re.I
)
_ARXIV_NOID_RE = re.compile(r"^arxiv e-prints$", re.I)
_IN_PRESS_RE = re.compile(r"^(?P<journal>[A-Za-z&.\s]+)$")
_PROC_RE = re.compile(
    r"^in\s(?P<editors>.+?),\s*eds?,\s*(?P<book>.+?)\s?Vol\.\s?(?P<volume>\d+)\s?of\s?"
    r"(?P<series>.+?),\s*(?P<chapter>.+?)\.?\s*pp?\.?\s*(?P<pages>\d+(?:[–-]\d+)?)$",
    re.S,
)
_BOOK_RE = re.compile(r"^(?P<title>.+?)\.\s*pp?\.\s*(?P<pages>\d+(?:[–-]\d+)?)$")
_BOOK_PUBLISHER_RE = re.compile(
    r"^(?P<title>.+)\.\s+(?P<publisher>[^.]+?)(?:,\s*doi:\s*(?P<doi>\S+))?$", re.S
)
_ET_AL_RE = re.compile(r"et\.?\s?al\.?", re.I)

_FOOTER_RE = re.compile(r"^MNRAS\s?000, \d+–(?:\d+|\?\?) \(\d{4}\)")
_NOISE_RE = [
    _FOOTER_RE,
    re.compile(r"^\d+\s+https?://"),
]
_RUNNING_HEADER_RE = re.compile(r"(?:^\d{1,4}\s+[^\W\d_])|(?:[^\W\d_]\s+\d{1,4}$)")

_SPACING_FIXES = [
    (re.compile(r",(?=\S)"), ", "),
    (re.compile(r"(?<=[^\W\d_])(?<![A-Z])(?=[A-Z]\.)"), " "),
    (re.compile(r"(?<=[A-Z]\.)(?=[A-Z]\.)"), " "),
    (re.compile(r"\bvan\s?(de[rn]?)(?=[A-Z]|\s|$)"), r"van \1"),
    (re.compile(r"\b(de|van|der|den|di|da|du|le|la|von|del)(?=[A-Z])"), r"\1 "),
]

_JOURNAL_ALIASES = {
    "The Astrophysical Journal": "ApJ",
    "The Astrophysical Journal Supplement Series": "ApJS",
    "The Astrophysical Journal Letters": "ApJL",
    "Astronomy & Astrophysics": "A&A",
    "Monthly Notices of the Royal Astronomical Society": "MNRAS",
    "ArXiv e-prints": "arXiv",
}


def normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text)


def _ascii_fold(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)
    ).lower()


def _repair_spacing(line: str) -> str:
    for pattern, replacement in _SPACING_FIXES:
        line = pattern.sub(replacement, line)
    return line


def is_entry_start(line: str) -> bool:
    return bool(_ENTRY_START_RE.match(_repair_spacing(line)))


def split_entries(raw: str) -> list[str]:
    entries: list[str] = []
    buf = ""
    after_footer = False
    for line in raw.splitlines():
        line = _repair_spacing(line.strip())
        if not line:
            continue
        if any(p.match(line) for p in _NOISE_RE):
            after_footer = bool(_FOOTER_RE.match(line))
            continue
        is_start = bool(_ENTRY_START_RE.match(line))
        if after_footer and not is_start and _RUNNING_HEADER_RE.search(line):
            after_footer = False
            continue
        after_footer = False
        has_year = bool(re.search(r",\s*(?:1[89]|20)\d{2}[a-z]?(?:,|$)", buf))
        continues = buf.endswith((",", "-")) or not has_year
        if buf and is_start and not continues:
            entries.append(buf)
            buf = line
        elif buf.endswith("-"):
            buf = buf[:-1] + line if line[0].islower() else buf + line
        else:
            buf = f"{buf} {line}".strip() if buf else line
    if buf:
        entries.append(buf)
    return entries


def _parse_authors(authors_str: str) -> tuple[list[Author], bool, list[str]]:
    issues: list[str] = []
    chunks = re.split(r"(?<=\.)\s*,\s*", authors_str.strip().rstrip(","))
    authors: list[Author] = []
    et_al = False
    for chunk in chunks:
        if _ET_AL_RE.fullmatch(chunk.strip()):
            et_al = True
            continue
        m = _AUTHOR_RE.match(chunk.strip())
        if not m:
            issues.append(f"unrecognised author: '{chunk}'")
            authors.append(Author(raw=chunk))
            continue
        a = Author(raw=chunk, surname=m["surname"], initials=m["initials"].strip())
        extra = m["extra"].strip()
        if extra:
            a.extra = extra
            if re.fullmatch(r"e\.\s?a\.", extra):
                issues.append(f"truncated author list ('{extra}' = et al.) after {a.surname}")
            elif re.fullmatch(r"v\.\s?d\.", extra):
                issues.append(
                    f"inverted surname prefix: '{chunk}' (should be 'van der {a.surname}')"
                )
            else:
                issues.append(f"unexpected text after author: '{chunk}'")
        authors.append(a)
    return authors, et_al, issues


def parse_entry(entry: str) -> ParsedReference:
    m = _SPLIT_RE.match(entry)
    if not m:
        return ParsedReference(raw_text=entry, issues=["no year found (expected ', YYYY,')"])

    authors, et_al, issues = _parse_authors(m["authors"])
    result = ParsedReference(
        raw_text=entry, authors=authors, et_al=et_al, year=m["year"], issues=issues
    )
    rest = (m["rest"] or "").strip()

    if mm := _JOURNAL_RE.match(rest):
        journal = _JOURNAL_ALIASES.get(mm["journal"].strip(), mm["journal"].strip())
        page = mm["page"]
        result.type = ReferenceType.JOURNAL
        result.journal = journal
        result.volume = mm["volume"]
        result.page = page
        if journal != mm["journal"].strip():
            result.issues.append(f"full journal name instead of abbreviation -> {journal}")
        if page[0].isalpha():
            result.page_kind = {
                "L": "page in the Letters section",
                "A": "article number (A&A, no pages)",
            }.get(page[0], "page with a prefix")
        elif journal in {"ApJS", "A&ARv"} and page.isdigit() and int(page) < 500:
            result.page_kind = "probably an article number"
    elif mm := _ARXIV_RE.match(rest):
        result.type = ReferenceType.ARXIV
        result.arxiv_id = mm["arxiv_id"]
        result.issues.append("preprint - check whether a published version exists")
    elif _ARXIV_NOID_RE.match(rest):
        result.type = ReferenceType.ARXIV
        result.issues.append("arXiv WITHOUT an identifier - the work cannot be pinned down")
    elif mm := _PROC_RE.match(rest):
        result.type = ReferenceType.PROCEEDINGS
        result.editors = mm["editors"].strip()
        result.book = mm["book"].strip()
        result.volume = mm["volume"].strip()
        result.series = mm["series"].strip()
        result.chapter = mm["chapter"].strip()
        result.pages = mm["pages"].strip()
    elif mm := _BOOK_RE.match(rest):
        result.type = ReferenceType.BOOK
        result.title = mm["title"].strip()
        result.pages = mm["pages"]
        result.issues.append("book/chapter without editors, publisher and series")
    elif mm := _IN_PRESS_RE.match(rest):
        result.type = ReferenceType.IN_PRESS
        result.journal = mm["journal"].strip()
        result.issues.append("no volume and page (accepted / in press)")
    elif mm := _BOOK_PUBLISHER_RE.match(rest):
        result.type = ReferenceType.BOOK
        result.title = mm["title"].strip()
        result.publisher = mm["publisher"].strip()
        result.doi = mm["doi"]
    else:
        result.issues.append(f"unrecognised part after the year: '{rest}'")
    return result


def cross_checks(parsed: list[ParsedReference]) -> list[str]:
    report: list[str] = []
    groups: defaultdict[tuple[str, str], list[ParsedReference]] = defaultdict(list)
    for p in parsed:
        if p.authors and p.authors[0].surname is not None and p.year is not None:
            groups[(p.authors[0].surname, p.year)].append(p)
    for (surname, year), items in groups.items():
        if len(items) > 1 and not year[-1].isalpha():
            report.append(
                f"{surname} {year}: {len(items)} entries without 'a/b' suffixes "
                f"(the in-text citation '{surname} et al. {year}' is ambiguous)"
            )
    variants: defaultdict[tuple[str, str], set[str]] = defaultdict(set)
    for p in parsed:
        for a in p.authors:
            if a.surname is not None and a.initials is not None:
                variants[(_ascii_fold(a.surname), a.initials[:2])].add(a.surname)
    for names in variants.values():
        if len(names) > 1:
            report.append(f"inconsistent surname spelling: {sorted(names)}")
    return report

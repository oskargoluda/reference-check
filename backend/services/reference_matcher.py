"""Decides which candidate record returned by a source is the work a reference cites.

Pure functions, no I/O. Sources only return candidates; the decision lives here so that every
source is judged by the same rules.
"""

import re
import unicodedata
from collections.abc import Sequence
from difflib import SequenceMatcher

from backend.schemas.reference import ParsedReference
from backend.schemas.verification import SourceRecord

_YEAR_RE = re.compile(r"(?:19|20)\d{2}")
_NON_ALNUM_RE = re.compile(r"[^0-9a-z]+")


def find_match(
    reference: ParsedReference, records: Sequence[SourceRecord], title_threshold: float
) -> SourceRecord | None:
    """Return the best candidate that matches the reference, or None."""
    best: SourceRecord | None = None
    best_score = 0.0
    for record in records:
        score = _score(reference, record, title_threshold)
        if score is not None and score > best_score:
            best, best_score = record, score
    return best


def author_mismatch(reference: ParsedReference, record: SourceRecord) -> str | None:
    """A warning when the record lists authors but the reference's first author is not among them.

    A matching DOI with other authors is the mark of an invented citation. Nothing is said when
    either side has no authors to compare (many ORCID works list no contributors).
    """
    if not (reference.authors and reference.authors[0].surname and record.authors):
        return None
    surname = reference.authors[0].surname
    if _word_in(surname, record.authors):
        return None
    return f'First author "{surname}" of the reference is not among the authors of this record.'


def _score(
    reference: ParsedReference, record: SourceRecord, title_threshold: float
) -> float | None:
    if _identifier_matches(reference, record):
        return 2.0
    if not _year_is_plausible(reference.year, record.published):
        return None

    scores = [
        1.0 if _matches_volume_and_page(reference, record) else 0.0,
        _title_similarity(reference, record, title_threshold),
        1.0 if _title_is_in_raw_text(reference, record) else 0.0,
        1.0 if _volume_and_page_are_in_raw_text(reference, record) else 0.0,
    ]
    best = max(scores)
    return best if best > 0 else None


def _identifier_matches(reference: ParsedReference, record: SourceRecord) -> bool:
    if reference.arxiv_id and _strip_version(reference.arxiv_id) == record.arxiv_id:
        return True
    return bool(reference.doi and record.doi and _bare_doi(reference.doi) == _bare_doi(record.doi))


def _matches_volume_and_page(reference: ParsedReference, record: SourceRecord) -> bool:
    """Journal citations: first author, volume and first page identify the paper.

    The journal name is not compared: "MNRAS" in the reference is "Monthly Notices of the Royal
    Astronomical Society" in the source.
    """
    if not (reference.authors and reference.authors[0].surname):
        return False
    if not (reference.volume and reference.page and record.volume and record.page):
        return False
    if not _word_in(reference.authors[0].surname, record.authors):
        return False
    return _fold(reference.volume) == _fold(record.volume) and _first_page(
        reference.page
    ) == _first_page(record.page)


def _title_similarity(
    reference: ParsedReference, record: SourceRecord, title_threshold: float
) -> float:
    if not reference.title:
        return 0.0
    similarity = SequenceMatcher(
        None, _alnum(reference.title, " "), _alnum(record.title, " ")
    ).ratio()
    return similarity if similarity >= title_threshold else 0.0


def _title_is_in_raw_text(reference: ParsedReference, record: SourceRecord) -> bool:
    """For references we could not parse: the cited text contains the record's title and author.

    Needs at least three title words, so "Preface" does not match everything.
    """
    title = _alnum(record.title, " ")
    if len(title.split()) < 3 or not record.authors:
        return False
    first_author_surname = record.authors[0].split()[-1]
    return f" {title} " in f" {_alnum(reference.raw_text, ' ')} " and _word_in(
        first_author_surname, [reference.raw_text]
    )


def _volume_and_page_are_in_raw_text(reference: ParsedReference, record: SourceRecord) -> bool:
    """For references we could not parse that have no title ("Smith, J. 2009, ApJ, 697, L58").

    The cited text contains the record's first author, volume and first page as whole words.
    """
    if reference.volume or not (record.authors and record.volume and record.page):
        return False
    words = f" {_alnum(reference.raw_text, ' ')} "
    first_author_surname = record.authors[0].split()[-1]
    return (
        f" {_alnum(record.volume)} " in words
        and f" {_alnum(_first_page(record.page))} " in words
        and _word_in(first_author_surname, [reference.raw_text])
    )


def _year_is_plausible(reference_year: str | None, published: str | None) -> bool:
    """A preprint can come years before the journal paper, but not after it.

    One year of slack covers papers cited with the following year's issue date.
    """
    reference_match = _YEAR_RE.search(reference_year or "")
    published_match = _YEAR_RE.search(published or "")
    if not reference_match or not published_match:
        return True
    return int(published_match.group()) <= int(reference_match.group()) + 1


def _word_in(word: str, texts: list[str]) -> bool:
    """Whether `word` appears as a whole word, ignoring case, accents and punctuation."""
    needle = f" {_alnum(word, ' ')} "
    return any(needle in f" {_alnum(text, ' ')} " for text in texts)


def _first_page(page: str) -> str:
    return _fold(re.split(r"[-\u2013\u2014]", page)[0]).strip()


def _bare_doi(doi: str) -> str:
    return doi.strip().casefold().rstrip(".,;")


def _strip_version(arxiv_id: str) -> str:
    return re.sub(r"v\d+$", "", arxiv_id)


def _fold(text: str) -> str:
    """Lower-case and drop accents, so "Šimon" in a PDF matches "Simon" on arXiv."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def _alnum(text: str, separator: str = "") -> str:
    return _NON_ALNUM_RE.sub(separator, _fold(text)).strip()

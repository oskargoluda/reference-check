"""Parses the author list of a reference in the layouts the common citation styles use.

    surname first   Anderson, J., Piotto, G., & King, I. R.   (APA, Harvard, AAS, Chicago, MLA)
                    Bastian N., Lardo C.                        (MNRAS-like, inside other styles)
    initials first  A. B. Smith, C. Doe, and E. F. Roe          (IEEE, ACM, CVPR, APS, Nature)
    Vancouver       Lesser LI, Ebbeling CB, Goozner M           (Vancouver, NLM, AMA, PLOS)

A list is accepted only when every part of it is recognised, so a title or a journal name is not
mistaken for authors. Pure functions, no I/O.
"""

import re

from backend.schemas.reference import Author

_UPPER = "A-ZÀ-ÖØ-ÞĀ-ž"
_PARTICLE = r"(?:de|del|della|der|den|di|da|du|dos|le|la|van|von|ten|ter|al|el|bin|mac)"
_SURNAME = (
    rf"(?:{_PARTICLE}\s)*(?:[{_UPPER}]|{_PARTICLE}[{_UPPER}])[\w'’\-]+"
    rf"(?:\s[{_UPPER}][\w'’\-]*){{0,2}}"
)
_INITIALS = rf"(?:[{_UPPER}][a-z]?\.(?:\s?-\s?|\s)?)+"
_GIVEN_NAMES = (
    rf"(?:[{_UPPER}][a-zß-ÿ]+(?:[\s-][{_UPPER}][a-zß-ÿ]+)?(?:\s{_INITIALS})?"
    rf"|{_INITIALS}|[{_UPPER}])"
)

_SURNAME_RE = re.compile(_SURNAME)
_GIVEN_NAMES_RE = re.compile(_GIVEN_NAMES)
_SURNAME_INITIALS_RE = re.compile(rf"(?P<surname>{_SURNAME})\s+(?P<initials>{_INITIALS})")
_INITIALS_SURNAME_RE = re.compile(rf"(?P<initials>{_INITIALS})\s*(?P<surname>{_SURNAME})")
_FULL_NAME_RE = re.compile(rf"(?P<given>(?:[{_UPPER}][a-zß-ÿ]+\s){{1,2}})(?P<surname>{_SURNAME})")
_VANCOUVER_RE = re.compile(rf"(?P<surname>{_SURNAME})\s+(?P<initials>[{_UPPER}]{{1,4}})")
_ET_AL_RE = re.compile(r"et\.?\s?al\.?|and others|\.\.\.|…", re.IGNORECASE)
_CONJUNCTION_RE = re.compile(r"\s*,?\s*(?:&|\band\b)\s*")
_ELLIPSIS_RE = re.compile(r"\s*,?\s*(?:\.\.\.|…)\s*,?\s*")


def parse_authors(text: str) -> tuple[list[Author], bool] | None:
    """Return (authors, et_al) when the whole text is a list of people, else None."""
    text = text.strip().rstrip(",;:").strip()
    if not text or any(char.isdigit() for char in text):
        return None
    for parser in (_parse_surname_first, _parse_vancouver, _parse_initials_first):
        parsed = parser(text)
        if parsed is not None and parsed[0]:
            return parsed
    return None


def parse_organisation(text: str) -> list[Author] | None:
    """A corporate author ("Centers for Disease Control and Prevention."), kept as raw text."""
    text = text.strip().rstrip(".,;:").strip()
    words = text.split()
    if not words or len(words) > 12 or any(char.isdigit() for char in text):
        return None
    if not words[0][:1].isupper() or '"' in text or "“" in text:
        return None
    return [Author(raw=text)]


def _chunks(text: str) -> list[str]:
    text = _ELLIPSIS_RE.sub(", et al., ", text)
    text = _CONJUNCTION_RE.sub(", ", text)
    return [chunk.strip() for chunk in text.split(",") if chunk.strip()]


def _parse_surname_first(text: str) -> tuple[list[Author], bool] | None:
    chunks = _chunks(text)
    authors: list[Author] = []
    et_al = False
    i = 0
    while i < len(chunks):
        chunk = chunks[i]
        nxt = chunks[i + 1] if i + 1 < len(chunks) else None
        if _ET_AL_RE.fullmatch(chunk):
            et_al = True
            i += 1
        elif nxt is not None and _SURNAME_RE.fullmatch(chunk) and _GIVEN_NAMES_RE.fullmatch(nxt):
            authors.append(Author(raw=f"{chunk}, {nxt}", surname=chunk, initials=nxt))
            i += 2
        elif match := _SURNAME_INITIALS_RE.fullmatch(chunk):
            authors.append(_author(chunk, match["surname"], match["initials"]))
            i += 1
        elif authors and (author := _name_in_natural_order(chunk)):
            authors.append(author)
            i += 1
        else:
            return None
    return authors, et_al


def _name_in_natural_order(chunk: str) -> Author | None:
    match = _INITIALS_SURNAME_RE.fullmatch(chunk) or _FULL_NAME_RE.fullmatch(chunk)
    if match is None:
        return None
    given = match.groupdict().get("initials") or match.groupdict().get("given") or ""
    return _author(chunk, match["surname"], given)


def _parse_initials_first(text: str) -> tuple[list[Author], bool] | None:
    authors: list[Author] = []
    et_al = False
    for chunk in _chunks(text):
        if _ET_AL_RE.fullmatch(chunk):
            et_al = True
        elif match := _INITIALS_SURNAME_RE.fullmatch(chunk):
            authors.append(_author(chunk, match["surname"], match["initials"]))
        else:
            return None
    return authors, et_al


def _parse_vancouver(text: str) -> tuple[list[Author], bool] | None:
    authors: list[Author] = []
    et_al = False
    for chunk in _chunks(text):
        if _ET_AL_RE.fullmatch(chunk):
            et_al = True
        elif match := _VANCOUVER_RE.fullmatch(chunk):
            authors.append(_author(chunk, match["surname"], match["initials"]))
        else:
            return None
    return authors, et_al


def _author(raw: str, surname: str, initials: str) -> Author:
    return Author(raw=raw, surname=surname.strip(), initials=initials.strip() or None)

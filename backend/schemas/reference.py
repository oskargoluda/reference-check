"""Schemas describing references extracted from a paper."""

from enum import StrEnum

from pydantic import BaseModel


class ReferenceType(StrEnum):
    JOURNAL = "journal"
    ARXIV = "arxiv"
    IN_PRESS = "in_press"
    PROCEEDINGS = "proceedings"
    BOOK = "book"
    UNPARSED = "unparsed"


class Author(BaseModel):
    raw: str
    surname: str | None = None
    initials: str | None = None
    extra: str | None = None


class ParsedReference(BaseModel):
    """What can be read from the reference text alone, before any lookup."""

    raw_text: str
    type: ReferenceType = ReferenceType.UNPARSED
    authors: list[Author] = []
    et_al: bool = False
    year: str | None = None
    journal: str | None = None
    volume: str | None = None
    page: str | None = None
    page_kind: str | None = None
    arxiv_id: str | None = None
    editors: str | None = None
    book: str | None = None
    series: str | None = None
    chapter: str | None = None
    title: str | None = None
    pages: str | None = None
    publisher: str | None = None
    doi: str | None = None
    issues: list[str] = []


class Reference(ParsedReference):
    index: int


class ExtractedReferences(BaseModel):
    references: list[Reference]
    # Problems that only show up across the whole list, e.g. ambiguous author-year citations.
    issues: list[str] = []

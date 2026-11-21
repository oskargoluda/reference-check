"""Schemas describing the outcome of looking a reference up in external sources."""

from enum import StrEnum

from pydantic import BaseModel


class SourceStatus(StrEnum):
    FOUND = "found"
    NOT_FOUND = "not_found"
    # The reference has too little data to build a query for this source.
    INSUFFICIENT_DATA = "insufficient_data"
    ERROR = "error"


class SourceRecord(BaseModel):
    """A work as described by a source, independent of which source it came from."""

    source: str
    url: str
    title: str
    authors: list[str] = []
    published: str | None = None
    journal_ref: str | None = None
    arxiv_id: str | None = None
    doi: str | None = None
    container: str | None = None
    volume: str | None = None
    page: str | None = None
    # ORCID iDs ("0000-0002-1825-0097") of people the source ties to the work.
    author_orcids: list[str] = []


class SourceQuery(BaseModel):
    """One HTTP exchange with a source, kept so a wrong verdict can be debugged."""

    url: str
    status_code: int
    response_body: str


class SearchResult(BaseModel):
    records: list[SourceRecord]
    queries: list[SourceQuery] = []


class SourceCheck(BaseModel):
    source: str
    status: SourceStatus
    record: SourceRecord | None = None
    message: str | None = None
    # The work was found, but something about it deserves a look, e.g. different authors.
    warnings: list[str] = []
    queries: list[SourceQuery] = []


class VerificationResult(BaseModel):
    checks: list[SourceCheck]
    # Too few sources found the reference to settle it; the LLM should search the web for it.
    needs_llm_check: bool = False

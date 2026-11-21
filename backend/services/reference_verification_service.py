"""Looks a reference up in every configured source and reports what each one found."""

from collections.abc import Collection, Sequence

from backend.clients.sources.base import ReferenceSource
from backend.core.exceptions import SourceError
from backend.schemas.reference import ParsedReference
from backend.schemas.verification import SourceCheck, SourceRecord, SourceStatus, VerificationResult
from backend.services.reference_matcher import author_mismatch, find_match


class ReferenceVerificationService:
    def __init__(
        self,
        sources: Sequence[ReferenceSource],
        title_match_threshold: float,
        llm_check_max_found_sources: int,
    ) -> None:
        self._sources = sources
        self._title_match_threshold = title_match_threshold
        self._llm_check_max_found_sources = llm_check_max_found_sources

    @property
    def source_names(self) -> list[str]:
        return [source.name for source in self._sources]

    async def verify(
        self, reference: ParsedReference, only: Collection[str] | None = None
    ) -> VerificationResult:
        """Check the sources in order; what one finds is handed to the next ones.

        `only` limits the check to the sources with these names (None: all). A source left out
        has no entry in the result, as if it did not exist.

        Most references have no title (MNRAS style), which arXiv cannot search without. A source
        earlier in the list (Crossref) can recover it, so the order of `sources` matters.
        Sources run one after another also because each of them is rate limited.
        """
        checks: list[SourceCheck] = []
        for source in self._sources:
            if only is not None and source.name not in only:
                continue
            check = await self._check(source, reference)
            checks.append(check)
            if check.record is not None:
                reference = _enriched(reference, check.record)
        found = sum(check.status is SourceStatus.FOUND for check in checks)
        return VerificationResult(
            checks=checks, needs_llm_check=found <= self._llm_check_max_found_sources
        )

    async def _check(self, source: ReferenceSource, reference: ParsedReference) -> SourceCheck:
        if not source.can_search(reference):
            return SourceCheck(
                source=source.name,
                status=SourceStatus.INSUFFICIENT_DATA,
                message="The reference has too little data to search this source.",
            )

        # A failing source must not hide the answers of the others.
        try:
            result = await source.search(reference)
        except SourceError as exc:
            return SourceCheck(source=source.name, status=SourceStatus.ERROR, message=str(exc))

        match = find_match(reference, result.records, self._title_match_threshold)
        if match is None:
            return SourceCheck(
                source=source.name, status=SourceStatus.NOT_FOUND, queries=result.queries
            )
        warning = author_mismatch(reference, match)
        return SourceCheck(
            source=source.name,
            status=SourceStatus.FOUND,
            record=match,
            warnings=[warning] if warning else [],
            queries=result.queries,
        )


def _enriched(reference: ParsedReference, record: SourceRecord) -> ParsedReference:
    """Fill in the fields the reference lacks from a record that passed the matcher."""
    updates: dict[str, str] = {}
    if not reference.title:
        updates["title"] = record.title
    if not reference.doi and record.doi:
        updates["doi"] = record.doi
    return reference.model_copy(update=updates)

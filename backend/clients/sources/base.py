"""Interface every reference source (arXiv, Crossref, ...) implements."""

from typing import Protocol

from backend.schemas.reference import ParsedReference
from backend.schemas.verification import SearchResult


class ReferenceSource(Protocol):
    """A place to look references up.

    Sources are queried in order and each receives the reference as enriched by the earlier ones
    (see ReferenceVerificationService), so a source may rely on e.g. a title found by another.
    """

    name: str

    def can_search(self, reference: ParsedReference) -> bool:
        """Whether the reference has enough data to build a query for this source."""
        ...

    async def search(self, reference: ParsedReference) -> SearchResult:
        """Return candidate records. Deciding which one is the cited work is not its job.

        Raises SourceError when the source cannot be reached or answers with garbage.
        """
        ...

"""Turns an uploaded PDF into a list of references."""

import asyncio

from backend.core.exceptions import ReferencesNotFoundError
from backend.schemas.reference import ExtractedReferences, Reference
from backend.services.document_parser import DocumentParser
from backend.services.footnote_extractor import FootnoteExtractor
from backend.services.reference_extractor import ReferenceExtractor


class ReferenceExtractionService:
    def __init__(
        self,
        parser: DocumentParser,
        extractor: ReferenceExtractor,
        footnote_extractor: FootnoteExtractor,
    ) -> None:
        self._parser = parser
        self._extractor = extractor
        self._footnote_extractor = footnote_extractor

    async def extract(self, pdf_bytes: bytes) -> ExtractedReferences:
        """The References section; without one, the citations in the footnotes."""
        document = await asyncio.to_thread(self._parser.extract, pdf_bytes)
        try:
            return self._extractor.extract(document.text)
        except ReferencesNotFoundError:
            footnotes = self._footnote_extractor.extract(document)
            if not footnotes.references:
                raise

        issues = ["No References section was found; the references were taken from the footnotes."]
        if footnotes.skipped:
            issues.append(
                f"{footnotes.skipped} footnote(s) left out: comments, 'Ibid.', short notes "
                "or repeats of an earlier footnote."
            )
        references = [
            Reference(index=i, **reference.model_dump())
            for i, reference in enumerate(footnotes.references, start=1)
        ]
        return ExtractedReferences(references=references, issues=issues)

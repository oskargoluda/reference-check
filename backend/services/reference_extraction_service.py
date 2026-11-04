"""Turns an uploaded PDF into a list of references."""

import asyncio

from backend.schemas.reference import ExtractedReferences
from backend.services.document_parser import DocumentParser
from backend.services.reference_extractor import ReferenceExtractor


class ReferenceExtractionService:
    def __init__(self, parser: DocumentParser, extractor: ReferenceExtractor) -> None:
        self._parser = parser
        self._extractor = extractor

    async def extract(self, pdf_bytes: bytes) -> ExtractedReferences:
        # pypdf is blocking, so keep it off the event loop.
        text = await asyncio.to_thread(self._parser.extract_text, pdf_bytes)
        return self._extractor.extract(text)

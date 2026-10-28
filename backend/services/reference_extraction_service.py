"""Turns an uploaded PDF into a list of references."""

import asyncio

from backend.schemas.reference import Reference
from backend.services.document_parser import DocumentParser
from backend.services.reference_extractor import ReferenceExtractor


class ReferenceExtractionService:
    def __init__(self, parser: DocumentParser, extractor: ReferenceExtractor) -> None:
        self._parser = parser
        self._extractor = extractor

    async def extract(self, pdf_bytes: bytes) -> list[Reference]:
        # pypdf is blocking, so keep it off the event loop.
        text = await asyncio.to_thread(self._parser.extract_text, pdf_bytes)
        entries = self._extractor.extract(text)
        return [Reference(index=i, raw_text=entry) for i, entry in enumerate(entries, start=1)]

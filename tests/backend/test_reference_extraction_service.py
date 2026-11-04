import pytest

from backend.core.exceptions import ReferencesNotFoundError
from backend.services.document_parser import DocumentParser
from backend.services.reference_extraction_service import ReferenceExtractionService
from backend.services.reference_extractor import ReferenceExtractor


class FakeParser(DocumentParser):
    def __init__(self, text: str) -> None:
        self._text = text

    def extract_text(self, pdf_bytes: bytes) -> str:
        return self._text


async def test_returns_numbered_references() -> None:
    parser = FakeParser("References\n[1] First. 2020.\n[2] Second. 2021.")
    service = ReferenceExtractionService(parser, ReferenceExtractor())

    result = await service.extract(b"ignored")

    assert [(r.index, r.raw_text) for r in result.references] == [
        (1, "First. 2020."),
        (2, "Second. 2021."),
    ]


async def test_propagates_missing_references_section() -> None:
    service = ReferenceExtractionService(FakeParser("No bibliography here."), ReferenceExtractor())

    with pytest.raises(ReferencesNotFoundError):
        await service.extract(b"ignored")

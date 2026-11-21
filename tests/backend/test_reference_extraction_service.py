import pytest

from backend.core.exceptions import ReferencesNotFoundError
from backend.schemas.document import DocumentPage, ParsedDocument, TextLine
from backend.services.document_parser import DocumentParser
from backend.services.footnote_extractor import FootnoteExtractor
from backend.services.reference_extraction_service import ReferenceExtractionService
from backend.services.reference_extractor import ReferenceExtractor

FOOTNOTE = "1 Smith, J. (2020). A title. Nature, 581, 12-15."


class FakeParser(DocumentParser):
    def __init__(self, text: str, lines: list[TextLine] | None = None) -> None:
        self._document = ParsedDocument(text=text, pages=[DocumentPage(lines=lines or [])])

    def extract(self, pdf_bytes: bytes) -> ParsedDocument:
        return self._document


def service(parser: DocumentParser) -> ReferenceExtractionService:
    return ReferenceExtractionService(parser, ReferenceExtractor(), FootnoteExtractor())


async def test_returns_numbered_references() -> None:
    parser = FakeParser("References\n[1] First. 2020.\n[2] Second. 2021.")

    result = await service(parser).extract(b"ignored")

    assert [(r.index, r.raw_text) for r in result.references] == [
        (1, "First. 2020."),
        (2, "Second. 2021."),
    ]


async def test_falls_back_to_footnotes_without_a_references_section() -> None:
    lines = [
        TextLine(text="Body text that cites a paper.1", font_size=10, y=700),
        TextLine(text=FOOTNOTE, font_size=7, y=100),
    ]

    result = await service(FakeParser("Body text", lines)).extract(b"ignored")

    assert [(r.index, r.journal, r.volume) for r in result.references] == [(1, "Nature", "581")]
    assert result.issues[0].startswith("No References section was found")


async def test_propagates_missing_references_section_without_footnotes() -> None:
    lines = [TextLine(text="No bibliography here.", font_size=10, y=700)]

    with pytest.raises(ReferencesNotFoundError):
        await service(FakeParser("No bibliography here.", lines)).extract(b"ignored")

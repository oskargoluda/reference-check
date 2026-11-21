import pytest

from backend.core.exceptions import InvalidPdfError
from backend.services.document_parser import DocumentParser
from tests.backend.pdf_factory import build_pdf, build_pdf_pages


def test_extracts_text_from_a_pdf() -> None:
    pdf = build_pdf(["Hello world", "Second line"])

    text = DocumentParser().extract(pdf).text

    assert "Hello world" in text
    assert "Second line" in text


def test_reports_the_size_and_height_of_each_line_per_page() -> None:
    pdf = build_pdf_pages(
        [[("Body text", 10, 700), ("1 Small print", 7, 100)], [("Next page", 10, 700)]]
    )

    document = DocumentParser().extract(pdf)

    assert [
        [(line.text, line.font_size, line.y) for line in page.lines] for page in document.pages
    ] == [
        [("Body text", 10, 700), ("1 Small print", 7, 100)],
        [("Next page", 10, 700)],
    ]


def test_rejects_a_file_that_is_not_a_pdf() -> None:
    with pytest.raises(InvalidPdfError):
        DocumentParser().extract(b"plain text, not a pdf")


def test_rejects_a_corrupted_pdf() -> None:
    with pytest.raises(InvalidPdfError):
        DocumentParser().extract(b"%PDF-1.4\nthis is not a valid body")

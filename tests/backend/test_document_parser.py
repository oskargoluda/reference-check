import pytest

from backend.core.exceptions import InvalidPdfError
from backend.services.document_parser import DocumentParser
from tests.backend.pdf_factory import build_pdf


def test_extracts_text_from_a_pdf() -> None:
    pdf = build_pdf(["Hello world", "Second line"])

    text = DocumentParser().extract_text(pdf)

    assert "Hello world" in text
    assert "Second line" in text


def test_rejects_a_file_that_is_not_a_pdf() -> None:
    with pytest.raises(InvalidPdfError):
        DocumentParser().extract_text(b"plain text, not a pdf")


def test_rejects_a_corrupted_pdf() -> None:
    with pytest.raises(InvalidPdfError):
        DocumentParser().extract_text(b"%PDF-1.4\nthis is not a valid body")

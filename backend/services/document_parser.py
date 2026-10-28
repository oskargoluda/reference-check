"""Extracts plain text from an uploaded PDF."""

import io

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from backend.core.exceptions import InvalidPdfError

_PDF_MAGIC = b"%PDF-"


class DocumentParser:
    def extract_text(self, pdf_bytes: bytes) -> str:
        """Return the text of all pages. Blocking: call it via asyncio.to_thread."""
        if not pdf_bytes.startswith(_PDF_MAGIC):
            raise InvalidPdfError("The uploaded file is not a PDF.")

        try:
            reader = PdfReader(io.BytesIO(pdf_bytes))
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except PyPdfError as exc:
            raise InvalidPdfError("The PDF could not be read (corrupted or encrypted).") from exc

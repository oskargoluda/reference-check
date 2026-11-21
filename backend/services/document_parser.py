"""Extracts the text of an uploaded PDF, line by line with the size and position of each line."""

import io
import math
from collections import Counter
from dataclasses import dataclass, field

from pypdf import PageObject, PdfReader
from pypdf.errors import PyPdfError

from backend.core.exceptions import InvalidPdfError
from backend.schemas.document import DocumentPage, ParsedDocument, TextLine

_PDF_MAGIC = b"%PDF-"

_TransformationMatrix = tuple[float, float, float, float, float, float]


@dataclass
class _LineBuilder:
    """Collects the text pieces pypdf reports between two line breaks."""

    parts: list[str] = field(default_factory=list)
    sizes: Counter[float] = field(default_factory=Counter)
    heights: Counter[float] = field(default_factory=Counter)

    def add(self, text: str, size: float, y: float) -> None:
        self.parts.append(text)
        weight = len(text.strip())
        if weight:
            self.sizes[size] += weight
            self.heights[y] += weight

    def build(self) -> TextLine | None:
        text = "".join(self.parts)
        if not text.strip() or not self.sizes:
            return None
        return TextLine(
            text=text,
            font_size=self.sizes.most_common(1)[0][0],
            y=self.heights.most_common(1)[0][0],
        )


class DocumentParser:
    def extract(self, pdf_bytes: bytes) -> ParsedDocument:
        """Return the text of all pages and its lines. Blocking: call it via asyncio.to_thread."""
        if not pdf_bytes.startswith(_PDF_MAGIC):
            raise InvalidPdfError("The uploaded file is not a PDF.")

        try:
            reader = PdfReader(io.BytesIO(pdf_bytes))
            pages = [_read_page(page) for page in reader.pages]
        except PyPdfError as exc:
            raise InvalidPdfError("The PDF could not be read (corrupted or encrypted).") from exc
        return ParsedDocument(
            text="\n".join(text for text, _ in pages),
            pages=[DocumentPage(lines=lines) for _, lines in pages],
        )


def _read_page(page: PageObject) -> tuple[str, list[TextLine]]:
    lines: list[TextLine] = []
    current = _LineBuilder()

    def visit(
        text: str,
        cm: _TransformationMatrix,
        tm: _TransformationMatrix,
        _font: object,
        font_size: float,
    ) -> None:
        nonlocal current
        matrix = _multiply(tm, cm)
        size = round(font_size * math.hypot(matrix[2], matrix[3]), 1)
        y = round(matrix[5], 1)
        pieces = text.split("\n")
        for index, piece in enumerate(pieces):
            if index > 0:
                if (line := current.build()) is not None:
                    lines.append(line)
                current = _LineBuilder()
            current.add(piece, size, y)

    text = page.extract_text(visitor_text=visit)
    if (line := current.build()) is not None:
        lines.append(line)
    return text or "", lines


def _multiply(a: _TransformationMatrix, b: _TransformationMatrix) -> _TransformationMatrix:
    return (
        a[0] * b[0] + a[1] * b[2],
        a[0] * b[1] + a[1] * b[3],
        a[2] * b[0] + a[3] * b[2],
        a[2] * b[1] + a[3] * b[3],
        a[4] * b[0] + a[5] * b[2] + b[4],
        a[4] * b[1] + a[5] * b[3] + b[5],
    )

"""Schemas describing the text of an uploaded PDF, with the layout details footnotes need."""

from pydantic import BaseModel


class TextLine(BaseModel):
    text: str
    font_size: float
    y: float


class DocumentPage(BaseModel):
    lines: list[TextLine]


class ParsedDocument(BaseModel):
    text: str
    pages: list[DocumentPage]

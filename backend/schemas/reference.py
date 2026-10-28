"""Schemas describing references extracted from a paper."""

from pydantic import BaseModel


class Reference(BaseModel):
    index: int
    raw_text: str


class ExtractedReferences(BaseModel):
    references: list[Reference]

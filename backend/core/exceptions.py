"""Domain exceptions. Services raise them; the API layer maps them to HTTP responses."""


class ReferenceCheckError(Exception):
    """Base class for all domain errors."""


class InvalidPdfError(ReferenceCheckError):
    """The uploaded file is not a readable PDF."""


class ReferencesNotFoundError(ReferenceCheckError):
    """The document has no references section, or the section contains no entries."""


class SourceError(ReferenceCheckError):
    """A reference source was unreachable or returned something unusable."""


class LlmError(ReferenceCheckError):
    """The LLM server was unreachable or returned something unusable."""

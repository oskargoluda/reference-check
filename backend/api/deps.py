"""FastAPI dependencies. The single place where services are assembled from their parts."""

from backend.services.document_parser import DocumentParser
from backend.services.reference_extraction_service import ReferenceExtractionService
from backend.services.reference_extractor import ReferenceExtractor


def get_reference_extraction_service() -> ReferenceExtractionService:
    return ReferenceExtractionService(DocumentParser(), ReferenceExtractor())

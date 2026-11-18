"""FastAPI dependencies. The single place where services are assembled from their parts."""

from functools import lru_cache

from backend.clients.sources.arxiv import ArxivSource
from backend.clients.sources.base import ReferenceSource
from backend.clients.sources.crossref import CrossrefSource
from backend.clients.sources.openalex import OpenAlexSource
from backend.core.config import get_settings
from backend.services.document_parser import DocumentParser
from backend.services.reference_extraction_service import ReferenceExtractionService
from backend.services.reference_extractor import ReferenceExtractor
from backend.services.reference_verification_service import ReferenceVerificationService


def get_reference_extraction_service() -> ReferenceExtractionService:
    return ReferenceExtractionService(DocumentParser(), ReferenceExtractor())


@lru_cache
def _get_sources() -> tuple[ReferenceSource, ...]:
    """Create the sources once: they hold the rate limiter and the lookup cache.

    The order matters: a source can only use what the ones before it found. Crossref goes first
    because it recovers the title of a reference; OpenAlex then looks the work up by DOI or title,
    and arXiv, the slowest, comes last because it can only search by title or arXiv id.
    To add a source, append it here.
    """
    settings = get_settings()
    return (
        CrossrefSource(
            base_url=settings.crossref_base_url,
            timeout_seconds=settings.crossref_timeout_seconds,
            min_interval_seconds=settings.crossref_min_interval_seconds,
            max_results=settings.crossref_max_results,
            contact_email=settings.contact_email,
        ),
        OpenAlexSource(
            base_url=settings.openalex_base_url,
            timeout_seconds=settings.openalex_timeout_seconds,
            min_interval_seconds=settings.openalex_min_interval_seconds,
            max_results=settings.openalex_max_results,
            contact_email=settings.contact_email,
            api_key=settings.openalex_api_key,
        ),
        ArxivSource(
            base_url=settings.arxiv_base_url,
            timeout_seconds=settings.arxiv_timeout_seconds,
            min_interval_seconds=settings.arxiv_min_interval_seconds,
            max_results=settings.arxiv_max_results,
        ),
    )


def get_reference_verification_service() -> ReferenceVerificationService:
    return ReferenceVerificationService(_get_sources(), get_settings().title_match_threshold)

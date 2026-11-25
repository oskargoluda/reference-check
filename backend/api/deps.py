"""FastAPI dependencies. The single place where services are assembled from their parts."""

from functools import lru_cache
from pathlib import Path

from backend.clients.llm.lmstudio import LmStudioClient
from backend.clients.sources.arxiv import ArxivSource
from backend.clients.sources.base import ReferenceSource
from backend.clients.sources.crossref import CrossrefSource
from backend.clients.sources.openalex import OpenAlexSource
from backend.clients.sources.orcid import OrcidSource
from backend.clients.web_search.searxng import SearxngSearch
from backend.core.config import get_settings
from backend.services.document_parser import DocumentParser
from backend.services.footnote_extractor import FootnoteExtractor
from backend.services.llm_reference_check_service import LlmReferenceCheckService
from backend.services.reference_extraction_service import ReferenceExtractionService
from backend.services.reference_extractor import ReferenceExtractor
from backend.services.reference_verification_service import ReferenceVerificationService

_PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"


def get_reference_extraction_service() -> ReferenceExtractionService:
    return ReferenceExtractionService(DocumentParser(), ReferenceExtractor(), FootnoteExtractor())


@lru_cache
def _get_sources() -> tuple[ReferenceSource, ...]:
    """Create the sources once: they hold the rate limiter and the lookup cache.

    The order matters: a source can only use what the ones before it found. Crossref goes first
    because it recovers the title of a reference; OpenAlex then looks the work up by DOI or title,
    and arXiv, the slowest, can only search by title or arXiv id. ORCID comes last: it needs the
    DOI (or title) that the sources before it recovered.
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
        OrcidSource(
            base_url=settings.orcid_base_url,
            token_url=settings.orcid_token_url,
            timeout_seconds=settings.orcid_timeout_seconds,
            min_interval_seconds=settings.orcid_min_interval_seconds,
            max_results=settings.orcid_max_results,
            title_match_threshold=settings.title_match_threshold,
            client_id=settings.orcid_client_id,
            client_secret=settings.orcid_client_secret,
        ),
    )


def get_reference_verification_service() -> ReferenceVerificationService:
    settings = get_settings()
    return ReferenceVerificationService(
        _get_sources(), settings.title_match_threshold, settings.llm_check_max_found_sources
    )


@lru_cache
def _get_web_search() -> SearxngSearch:
    """Created once: it holds the rate limiter and the lookup cache."""
    settings = get_settings()
    return SearxngSearch(
        base_url=settings.searxng_base_url,
        timeout_seconds=settings.searxng_timeout_seconds,
        min_interval_seconds=settings.searxng_min_interval_seconds,
        max_results=settings.searxng_max_results,
        categories=settings.searxng_categories,
    )


@lru_cache
def _get_prompt(name: str) -> str:
    return (_PROMPTS_DIR / name).read_text(encoding="utf-8")


def get_llm_reference_check_service() -> LlmReferenceCheckService:
    settings = get_settings()
    return LlmReferenceCheckService(
        llm=LmStudioClient(
            base_url=settings.llm_base_url,
            model=settings.llm_model,
            timeout_seconds=settings.llm_timeout_seconds,
            temperature=settings.llm_temperature,
            max_retries=settings.llm_max_retries,
            retry_delay_seconds=settings.llm_retry_delay_seconds,
        ),
        search=_get_web_search(),
        system_prompt=_get_prompt("llm_reference_search.md"),
        max_steps=settings.llm_max_steps,
    )

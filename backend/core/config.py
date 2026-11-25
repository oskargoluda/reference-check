"""Application settings loaded from environment variables / .env file."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    max_upload_mb: int = 20

    arxiv_base_url: str = "https://export.arxiv.org/api/query"
    arxiv_timeout_seconds: float = 15.0
    arxiv_min_interval_seconds: float = 3.0
    arxiv_max_results: int = 5

    crossref_base_url: str = "https://api.crossref.org/works"
    crossref_timeout_seconds: float = 15.0
    crossref_min_interval_seconds: float = 1.0
    crossref_max_results: int = 5
    contact_email: str | None = None

    openalex_base_url: str = "https://api.openalex.org/works"
    openalex_timeout_seconds: float = 15.0
    openalex_min_interval_seconds: float = 0.2
    openalex_max_results: int = 5
    openalex_api_key: str | None = None

    orcid_base_url: str = "https://pub.orcid.org/v3.0"
    orcid_token_url: str = "https://orcid.org/oauth/token"
    orcid_timeout_seconds: float = 15.0
    orcid_min_interval_seconds: float = 0.1
    orcid_max_results: int = 3
    orcid_client_id: str | None = None
    orcid_client_secret: str | None = None

    title_match_threshold: float = 0.9
    llm_check_max_found_sources: int = 1

    log_level: str = "INFO"

    llm_base_url: str = "http://localhost:1234/v1"
    llm_model: str | None = None
    llm_timeout_seconds: float = 300.0
    llm_temperature: float = 0.1
    llm_max_steps: int = 6
    llm_max_retries: int = 2
    llm_retry_delay_seconds: float = 2.0

    searxng_base_url: str = "http://localhost:8888"
    searxng_timeout_seconds: float = 20.0
    searxng_min_interval_seconds: float = 1.0
    searxng_max_results: int = 8
    searxng_categories: str = "general"


@lru_cache
def get_settings() -> Settings:
    return Settings()

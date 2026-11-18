"""Application settings loaded from environment variables / .env file."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    max_upload_mb: int = 20

    arxiv_base_url: str = "https://export.arxiv.org/api/query"
    arxiv_timeout_seconds: float = 15.0
    # arXiv asks for at most one request every 3 seconds.
    arxiv_min_interval_seconds: float = 3.0
    arxiv_max_results: int = 5

    crossref_base_url: str = "https://api.crossref.org/works"
    crossref_timeout_seconds: float = 15.0
    # The public pool allows one request per second; with contact_email we get a faster one.
    crossref_min_interval_seconds: float = 1.0
    crossref_max_results: int = 5
    # Sent to Crossref and OpenAlex (polite pool). No default: it is the operator's own address.
    contact_email: str | None = None

    openalex_base_url: str = "https://api.openalex.org/works"
    openalex_timeout_seconds: float = 15.0
    # Without a key OpenAlex allows 10 requests per second, with a free key 30.
    openalex_min_interval_seconds: float = 0.2
    openalex_max_results: int = 5
    # Optional. Without a key the daily budget is small and shared by everyone on the same IP,
    # so title searches are rejected (HTTP 429) once it runs out.
    # A free key: openalex.org/settings/api
    openalex_api_key: str | None = None

    title_match_threshold: float = 0.9


@lru_cache
def get_settings() -> Settings:
    return Settings()

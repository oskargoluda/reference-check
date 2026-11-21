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

    orcid_base_url: str = "https://pub.orcid.org/v3.0"
    orcid_token_url: str = "https://orcid.org/oauth/token"
    orcid_timeout_seconds: float = 15.0
    # The public API allows 12 requests per second, anonymous and registered alike.
    orcid_min_interval_seconds: float = 0.1
    # How many of the profiles found by the search are inspected for the work.
    orcid_max_results: int = 3
    # Optional, and only used together. Without them the anonymous API answers, with a daily quota
    # of 25k reads per IP address instead of 100k per client.
    # Free credentials: orcid.org/developer-tools (public API)
    orcid_client_id: str | None = None
    orcid_client_secret: str | None = None

    title_match_threshold: float = 0.9
    # "Check references" also asks the LLM about a reference that at most this many sources found:
    # one source alone can be a false match, none at all may be a gap in the sources.
    llm_check_max_found_sources: int = 1

    log_level: str = "INFO"

    # LM Studio's OpenAI-compatible server.
    llm_base_url: str = "http://localhost:1234/v1"
    # None: LM Studio answers with the model that is currently loaded.
    llm_model: str | None = None
    # A local model can need minutes for one answer, especially while it is being loaded.
    llm_timeout_seconds: float = 300.0
    llm_temperature: float = 0.1
    # Upper bound of LLM turns per reference, so a model that keeps searching cannot loop forever.
    llm_max_steps: int = 6

    # SearXNG: the web search the LLM uses, run locally with `docker compose up -d searxng`.
    searxng_base_url: str = "http://localhost:8888"
    # SearXNG waits for the slowest engine behind it, which can take several seconds.
    searxng_timeout_seconds: float = 20.0
    # The instance is local, but the engines behind it (Google, Brave, ...) block rapid queries.
    searxng_min_interval_seconds: float = 1.0
    searxng_max_results: int = 8
    # "general" (Google, Bing, Brave, ...): the "science" engines give poor results for citations.
    searxng_categories: str = "general"


@lru_cache
def get_settings() -> Settings:
    return Settings()

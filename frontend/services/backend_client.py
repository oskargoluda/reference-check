"""HTTP client for the FastAPI backend, the frontend's only way to reach it."""

import httpx
from pydantic import BaseModel, ValidationError


class Author(BaseModel):
    raw: str
    surname: str | None = None


class Reference(BaseModel):
    index: int
    raw_text: str
    type: str
    authors: list[Author] = []
    et_al: bool = False
    year: str | None = None
    journal: str | None = None
    volume: str | None = None
    issue: str | None = None
    page: str | None = None
    page_kind: str | None = None
    arxiv_id: str | None = None
    editors: str | None = None
    book: str | None = None
    series: str | None = None
    chapter: str | None = None
    title: str | None = None
    pages: str | None = None
    publisher: str | None = None
    doi: str | None = None
    url: str | None = None
    issues: list[str] = []

    @property
    def payload(self) -> dict[str, object]:
        """The reference as JSON-ready data, for sending back to the backend to be verified."""
        return self.model_dump(mode="json")

    @property
    def details(self) -> list[tuple[str, str]]:
        """Labelled fields the backend managed to parse, in display order."""
        authors = ", ".join(author.surname or author.raw for author in self.authors)
        if self.et_al:
            authors = f"{authors} et al."
        fields = [
            ("Authors", authors),
            ("Year", self.year),
            ("Journal", self.journal),
            ("Volume", self.volume),
            ("Issue", self.issue),
            ("Page", self.page),
            ("Page kind", self.page_kind),
            ("arXiv", self.arxiv_id),
            ("Title", self.title),
            ("Editors", self.editors),
            ("Book", self.book),
            ("Series", self.series),
            ("Chapter", self.chapter),
            ("Pages", self.pages),
            ("Publisher", self.publisher),
            ("DOI", self.doi),
            ("URL", self.url),
        ]
        return [(label, value) for label, value in fields if value]


class ExtractedReferences(BaseModel):
    references: list[Reference]
    issues: list[str] = []


class SourceRecord(BaseModel):
    url: str
    title: str
    authors: list[str] = []
    published: str | None = None
    journal_ref: str | None = None
    doi: str | None = None
    container: str | None = None
    volume: str | None = None
    page: str | None = None
    author_orcids: list[str] = []


class SourceQuery(BaseModel):
    url: str
    status_code: int
    response_body: str


class SourceCheck(BaseModel):
    source: str
    status: str
    record: SourceRecord | None = None
    message: str | None = None
    warnings: list[str] = []
    queries: list[SourceQuery] = []


class VerificationResult(BaseModel):
    checks: list[SourceCheck]
    needs_llm_check: bool = False


class WebSearchHit(BaseModel):
    title: str
    url: str
    snippet: str = ""


class LlmStep(BaseModel):
    kind: str
    text: str
    query: str | None = None
    hits: list[WebSearchHit] = []


class LlmCheckResult(BaseModel):
    status: str
    url: str | None = None
    title: str | None = None
    explanation: str | None = None
    steps: list[LlmStep] = []


class BackendError(Exception):
    """The backend rejected the request. The message is safe to show to the user."""


class BackendUnavailableError(BackendError):
    """The backend could not be reached."""


class BackendClient:
    def __init__(self, base_url: str, timeout_seconds: float = 60.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds

    def extract_references(self, filename: str, content: bytes) -> ExtractedReferences:
        """Upload a PDF and return the references found in it."""
        try:
            response = httpx.post(
                f"{self._base_url}/references/extract",
                files={"file": (filename, content, "application/pdf")},
                timeout=self._timeout_seconds,
            )
        except httpx.HTTPError as exc:
            raise BackendUnavailableError("The backend is not reachable. Is it running?") from exc

        if response.is_error:
            raise BackendError(_error_message(response))

        try:
            return ExtractedReferences.model_validate_json(response.content)
        except ValidationError as exc:
            raise BackendError("The backend returned an unexpected response.") from exc

    def verify_reference(
        self, reference: Reference, sources: list[str] | None = None
    ) -> VerificationResult:
        """Look one reference up in the external sources (None: in all of them)."""
        try:
            response = httpx.post(
                f"{self._base_url}/references/verify",
                params=[("source", name) for name in sources or []],
                json=reference.payload,
                timeout=self._timeout_seconds,
            )
        except httpx.HTTPError as exc:
            raise BackendUnavailableError("The backend is not reachable. Is it running?") from exc

        if response.is_error:
            raise BackendError(_error_message(response))

        try:
            return VerificationResult.model_validate_json(response.content)
        except ValidationError as exc:
            raise BackendError("The backend returned an unexpected response.") from exc

    def llm_check_reference(self, reference: Reference, timeout_seconds: float) -> LlmCheckResult:
        """Let the LLM search the web for one reference. Slow: a local LLM takes minutes."""
        try:
            response = httpx.post(
                f"{self._base_url}/references/llm-check",
                json=reference.payload,
                timeout=timeout_seconds,
            )
        except httpx.HTTPError as exc:
            raise BackendUnavailableError(
                "The backend is not reachable or the LLM check timed out."
            ) from exc

        if response.is_error:
            raise BackendError(_error_message(response))

        try:
            return LlmCheckResult.model_validate_json(response.content)
        except ValidationError as exc:
            raise BackendError("The backend returned an unexpected response.") from exc


def _error_message(response: httpx.Response) -> str:
    try:
        detail = response.json()["detail"]
    except (ValueError, KeyError, TypeError):
        return f"The backend returned an error ({response.status_code})."
    return detail if isinstance(detail, str) else f"Invalid request ({response.status_code})."

"""HTTP client for the FastAPI backend, the frontend's only way to reach it."""

import httpx


class BackendError(Exception):
    """The backend rejected the request. The message is safe to show to the user."""


class BackendUnavailableError(BackendError):
    """The backend could not be reached."""


class BackendClient:
    def __init__(self, base_url: str, timeout_seconds: float = 60.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout_seconds = timeout_seconds

    def extract_references(self, filename: str, content: bytes) -> list[str]:
        """Upload a PDF and return the raw text of each reference found in it."""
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

        payload = response.json()
        return [reference["raw_text"] for reference in payload["references"]]


def _error_message(response: httpx.Response) -> str:
    try:
        detail = response.json()["detail"]
    except (ValueError, KeyError, TypeError):
        return f"The backend returned an error ({response.status_code})."
    return detail if isinstance(detail, str) else f"Invalid request ({response.status_code})."

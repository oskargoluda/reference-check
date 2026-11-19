from fastapi.testclient import TestClient

from backend.api.deps import get_reference_verification_service
from backend.core.exceptions import SourceError
from backend.main import create_app
from backend.schemas.reference import ParsedReference
from backend.schemas.verification import SearchResult, SourceQuery, SourceRecord
from backend.services.reference_verification_service import ReferenceVerificationService

RECORD = SourceRecord(
    source="Fake",
    url="http://x/1",
    title="A study of globular clusters",
    authors=["F. I. Aros"],
    published="2023-01-29T18:00:00Z",
    journal_ref="MNRAS, 525, 3136",
)


QUERY = SourceQuery(url="http://x/?q=1", status_code=200, response_body="<feed/>")


class FakeSource:
    name = "Fake"

    def __init__(self, records: list[SourceRecord], error: SourceError | None = None) -> None:
        self._records = records
        self._error = error

    def can_search(self, reference: ParsedReference) -> bool:
        return bool(reference.title)

    async def search(self, reference: ParsedReference) -> SearchResult:
        if self._error:
            raise self._error
        return SearchResult(records=self._records, queries=[QUERY])


def make_client(source: FakeSource) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_reference_verification_service] = lambda: (
        ReferenceVerificationService(
            [source], title_match_threshold=0.9, llm_check_max_found_sources=1
        )
    )
    return TestClient(app)


BODY = {"index": 1, "raw_text": "x", "title": "A study of globular clusters"}


def test_returns_found_with_the_record() -> None:
    response = make_client(FakeSource([RECORD])).post("/references/verify", json=BODY)

    assert response.status_code == 200
    [check] = response.json()["checks"]
    assert check["status"] == "found"
    assert check["record"]["journal_ref"] == "MNRAS, 525, 3136"
    assert check["queries"] == [
        {"url": "http://x/?q=1", "status_code": 200, "response_body": "<feed/>"}
    ]


def test_returns_not_found_when_the_source_has_no_match() -> None:
    response = make_client(FakeSource([])).post("/references/verify", json=BODY)

    assert response.json()["checks"][0]["status"] == "not_found"


def test_returns_insufficient_data_for_a_reference_without_a_title() -> None:
    response = make_client(FakeSource([RECORD])).post(
        "/references/verify", json={"raw_text": "Smith J., 2020"}
    )

    assert response.json()["checks"][0]["status"] == "insufficient_data"


def test_reports_a_source_failure_in_the_result_not_as_an_http_error() -> None:
    source = FakeSource([], error=SourceError("arXiv could not be reached."))

    response = make_client(source).post("/references/verify", json=BODY)

    assert response.status_code == 200
    check = response.json()["checks"][0]
    assert (check["status"], check["message"]) == ("error", "arXiv could not be reached.")


def test_returns_422_for_an_invalid_body() -> None:
    response = make_client(FakeSource([])).post("/references/verify", json={"title": "no raw text"})

    assert response.status_code == 422

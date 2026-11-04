import httpx
import pytest
import respx

from frontend.services.backend_client import BackendClient, BackendError

BASE_URL = "http://backend.test"


@respx.mock
def test_returns_the_parsed_references() -> None:
    respx.post(f"{BASE_URL}/references/extract").respond(
        json={
            "references": [
                {
                    "index": 1,
                    "raw_text": "Smith J., 2020, MNRAS, 464, L36",
                    "type": "journal",
                    "authors": [{"raw": "Smith J.", "surname": "Smith", "initials": "J."}],
                    "year": "2020",
                    "journal": "MNRAS",
                    "issues": [],
                }
            ],
            "issues": ["inconsistent surname spelling: ['Smith', 'Smíth']"],
        }
    )

    result = BackendClient(BASE_URL).extract_references("paper.pdf", b"%PDF-")

    reference = result.references[0]
    assert reference.details == [("Authors", "Smith"), ("Year", "2020"), ("Journal", "MNRAS")]
    assert result.issues == ["inconsistent surname spelling: ['Smith', 'Smíth']"]


@respx.mock
def test_raises_when_the_backend_response_has_an_unexpected_shape() -> None:
    respx.post(f"{BASE_URL}/references/extract").mock(
        return_value=httpx.Response(200, json={"unexpected": True})
    )

    with pytest.raises(BackendError, match="unexpected response"):
        BackendClient(BASE_URL).extract_references("paper.pdf", b"%PDF-")

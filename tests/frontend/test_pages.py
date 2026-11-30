import io

import pytest
from flask import Flask
from flask.testing import FlaskClient

from frontend import create_app
from frontend.services.backend_client import (
    BackendClient,
    BackendError,
    BackendUnavailableError,
    ExtractedReferences,
    Reference,
    VerificationResult,
)


@pytest.fixture
def client() -> FlaskClient:
    app: Flask = create_app()
    return app.test_client()


def post_pdf(client: FlaskClient, name: str = "paper.pdf"):  # type: ignore[no-untyped-def]
    data = {"file": (io.BytesIO(b"%PDF-1.4 fake"), name)}
    return client.post("/", data=data, content_type="multipart/form-data")


def test_index_shows_the_upload_form(client: FlaskClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert b"Upload PDF" in response.data


def test_pages_load_the_script_that_prevents_form_resubmission_on_refresh(
    client: FlaskClient,
) -> None:
    assert b"js/history.js" in client.get("/").data
    assert client.get("/static/js/history.js").status_code == 200


def test_upload_form_has_a_drop_zone_around_the_file_input(client: FlaskClient) -> None:
    html = client.get("/").data

    assert b'id="dropzone"' in html
    assert b'name="file"' in html
    assert b"js/dropzone.js" in html
    assert client.get("/static/js/dropzone.js").status_code == 200


def test_lists_the_references_returned_by_the_backend(
    client: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = ExtractedReferences(
        references=[
            Reference(index=1, raw_text="First <b>ref</b>", type="unparsed"),
            Reference(
                index=2,
                raw_text="Second",
                type="journal",
                journal="MNRAS",
                issues=["full journal name instead of abbreviation -> MNRAS"],
            ),
        ],
        issues=["Smith 2020: 2 entries without 'a/b' suffixes"],
    )
    monkeypatch.setattr(BackendClient, "extract_references", lambda self, filename, content: result)

    response = post_pdf(client)

    assert response.status_code == 200
    assert b"First &lt;b&gt;ref&lt;/b&gt;" in response.data
    assert b"Second" in response.data
    assert b"MNRAS" in response.data
    assert b"full journal name instead of abbreviation" in response.data
    assert b"Smith 2020: 2 entries" in response.data


def test_shows_an_error_when_no_file_is_chosen(client: FlaskClient) -> None:
    response = client.post("/", data={}, content_type="multipart/form-data")

    assert response.status_code == 400
    assert b"Choose a PDF file first." in response.data


def test_shows_the_backend_error_message(
    client: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(self: BackendClient, filename: str, content: bytes) -> ExtractedReferences:
        raise BackendError("No References section was found in the document.")

    monkeypatch.setattr(BackendClient, "extract_references", fail)

    response = post_pdf(client)

    assert response.status_code == 400
    assert b"No References section was found" in response.data


def test_returns_502_when_the_backend_is_unreachable(
    client: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(self: BackendClient, filename: str, content: bytes) -> ExtractedReferences:
        raise BackendUnavailableError("The backend is not reachable. Is it running?")

    monkeypatch.setattr(BackendClient, "extract_references", fail)

    assert post_pdf(client).status_code == 502


def test_marks_each_reference_for_verification(
    client: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = ExtractedReferences(
        references=[Reference(index=1, raw_text="Smith & Co's paper", type="unparsed")]
    )
    monkeypatch.setattr(BackendClient, "extract_references", lambda self, filename, content: result)

    response = post_pdf(client)

    assert b'data-verify-url="/verify"' in response.data
    assert b"data-reference='" in response.data
    assert b"js/verify.js" in response.data
    assert b"Smith & Co's" not in response.data


def test_verify_returns_the_backend_result_as_json(
    client: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = VerificationResult.model_validate(
        {"checks": [{"source": "arXiv", "status": "not_found"}]}
    )
    monkeypatch.setattr(BackendClient, "verify_reference", lambda self, reference, sources: result)

    response = client.post("/verify", json={"index": 1, "raw_text": "x", "type": "unparsed"})

    assert response.status_code == 200
    assert response.get_json()["checks"][0]["status"] == "not_found"


def test_verify_rejects_an_invalid_reference(client: FlaskClient) -> None:
    response = client.post("/verify", json={"nonsense": True})

    assert response.status_code == 400


def test_verify_returns_502_when_the_backend_is_unreachable(
    client: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(
        self: BackendClient, reference: Reference, sources: list[str] | None
    ) -> VerificationResult:
        raise BackendUnavailableError("The backend is not reachable. Is it running?")

    monkeypatch.setattr(BackendClient, "verify_reference", fail)

    response = client.post("/verify", json={"index": 1, "raw_text": "x", "type": "unparsed"})

    assert response.status_code == 502
    assert "not reachable" in response.get_json()["error"]


def test_shows_a_checklist_of_sources_with_crossref_fixed_and_everything_ticked(
    client: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = ExtractedReferences(references=[Reference(index=1, raw_text="x", type="unparsed")])
    monkeypatch.setattr(BackendClient, "extract_references", lambda self, filename, content: result)

    html = post_pdf(client).data.decode()

    for name in ("Crossref", "OpenAlex", "arXiv", "ORCID"):
        assert f'name="source" value="{name}" checked' in html
    assert 'value="Crossref" checked disabled' in html
    assert 'value="OpenAlex" checked disabled' not in html
    assert 'id="use-llm" checked' in html


def test_verify_passes_the_chosen_sources_to_the_backend(
    client: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[list[str] | None] = []

    def fake(self: BackendClient, reference: Reference, sources: list[str] | None) -> object:
        seen.append(sources)
        return VerificationResult(checks=[])

    monkeypatch.setattr(BackendClient, "verify_reference", fake)

    response = client.post(
        "/verify?source=Crossref&source=ORCID",
        json={"index": 1, "raw_text": "x", "type": "unparsed"},
    )

    assert response.status_code == 200
    assert seen == [["Crossref", "ORCID"]]

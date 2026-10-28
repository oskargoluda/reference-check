import io

import pytest
from flask import Flask
from flask.testing import FlaskClient

from frontend import create_app
from frontend.services.backend_client import (
    BackendClient,
    BackendError,
    BackendUnavailableError,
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


def test_lists_the_references_returned_by_the_backend(
    client: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        BackendClient,
        "extract_references",
        lambda self, filename, content: ["First <b>ref</b>", "Second"],
    )

    response = post_pdf(client)

    assert response.status_code == 200
    assert b"First &lt;b&gt;ref&lt;/b&gt;" in response.data  # output is escaped
    assert b"Second" in response.data


def test_shows_an_error_when_no_file_is_chosen(client: FlaskClient) -> None:
    response = client.post("/", data={}, content_type="multipart/form-data")

    assert response.status_code == 400
    assert b"Choose a PDF file first." in response.data


def test_shows_the_backend_error_message(
    client: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(self: BackendClient, filename: str, content: bytes) -> list[str]:
        raise BackendError("No References section was found in the document.")

    monkeypatch.setattr(BackendClient, "extract_references", fail)

    response = post_pdf(client)

    assert response.status_code == 400
    assert b"No References section was found" in response.data


def test_returns_502_when_the_backend_is_unreachable(
    client: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(self: BackendClient, filename: str, content: bytes) -> list[str]:
        raise BackendUnavailableError("The backend is not reachable. Is it running?")

    monkeypatch.setattr(BackendClient, "extract_references", fail)

    assert post_pdf(client).status_code == 502

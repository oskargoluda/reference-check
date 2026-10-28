from fastapi.testclient import TestClient

from backend.core.config import Settings, get_settings
from backend.main import create_app
from tests.backend.pdf_factory import build_pdf

PAPER_LINES = [
    "Some introduction text.",
    "References",
    "[1] A. Smith. First paper. Nature, 2020.",
    "[2] B. Doe. Second paper. Science, 2021.",
]


def upload(client: TestClient, content: bytes, filename: str = "paper.pdf"):  # type: ignore[no-untyped-def]
    return client.post(
        "/references/extract", files={"file": (filename, content, "application/pdf")}
    )


def test_returns_references_from_a_pdf() -> None:
    client = TestClient(create_app())

    response = upload(client, build_pdf(PAPER_LINES))

    assert response.status_code == 200
    assert response.json() == {
        "references": [
            {"index": 1, "raw_text": "A. Smith. First paper. Nature, 2020."},
            {"index": 2, "raw_text": "B. Doe. Second paper. Science, 2021."},
        ]
    }


def test_returns_400_for_a_file_that_is_not_a_pdf() -> None:
    response = upload(TestClient(create_app()), b"not a pdf")

    assert response.status_code == 400


def test_returns_422_when_the_pdf_has_no_references_section() -> None:
    response = upload(TestClient(create_app()), build_pdf(["Only an introduction."]))

    assert response.status_code == 422


def test_returns_413_when_the_file_exceeds_the_size_limit() -> None:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: Settings(max_upload_mb=0)

    response = upload(TestClient(app), build_pdf(PAPER_LINES))

    assert response.status_code == 413

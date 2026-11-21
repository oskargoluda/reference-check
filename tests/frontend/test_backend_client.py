import httpx
import pytest
import respx

from frontend.services.backend_client import BackendClient, BackendError, Reference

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


def test_shows_the_issue_and_the_url_of_a_reference() -> None:
    reference = Reference(
        index=1, raw_text="x", type="web", volume="25", issue="4", url="https://example.org"
    )

    assert reference.details == [
        ("Volume", "25"),
        ("Issue", "4"),
        ("URL", "https://example.org"),
    ]


@respx.mock
def test_raises_when_the_backend_response_has_an_unexpected_shape() -> None:
    respx.post(f"{BASE_URL}/references/extract").mock(
        return_value=httpx.Response(200, json={"unexpected": True})
    )

    with pytest.raises(BackendError, match="unexpected response"):
        BackendClient(BASE_URL).extract_references("paper.pdf", b"%PDF-")


@respx.mock
def test_returns_the_verification_result() -> None:
    route = respx.post(f"{BASE_URL}/references/verify").respond(
        json={
            "checks": [
                {
                    "source": "arXiv",
                    "status": "found",
                    "record": {
                        "source": "arXiv",
                        "url": "http://arxiv.org/abs/2301.12345v1",
                        "title": "A study",
                        "authors": ["F. I. Aros"],
                        "published": "2023-01-29T18:00:00Z",
                        "journal_ref": "MNRAS, 525, 3136",
                    },
                }
            ]
        }
    )

    result = BackendClient(BASE_URL).verify_reference(
        Reference(index=1, raw_text="Aros F. I., 2023", type="journal")
    )

    [check] = result.checks
    assert (check.source, check.status) == ("arXiv", "found")
    assert check.record is not None and check.record.journal_ref == "MNRAS, 525, 3136"
    assert route.calls.last.request.read().startswith(b"{")


@respx.mock
def test_keeps_the_publication_details_of_a_found_record() -> None:
    respx.post(f"{BASE_URL}/references/verify").respond(
        json={
            "checks": [
                {
                    "source": "OpenAlex",
                    "status": "found",
                    "record": {
                        "url": "https://doi.org/10.1093/mnras/stu2391",
                        "title": "A study",
                        "doi": "10.1093/mnras/stu2391",
                        "container": "MNRAS",
                        "volume": "447",
                        "page": "680-690",
                    },
                }
            ]
        }
    )

    result = BackendClient(BASE_URL).verify_reference(
        Reference(index=1, raw_text="Ge Z., 2014", type="journal")
    )

    record = result.checks[0].record
    assert record is not None
    assert (record.doi, record.container, record.volume, record.page) == (
        "10.1093/mnras/stu2391",
        "MNRAS",
        "447",
        "680-690",
    )


@respx.mock
def test_raises_when_verification_is_rejected_by_the_backend() -> None:
    respx.post(f"{BASE_URL}/references/verify").respond(status_code=500)

    with pytest.raises(BackendError, match="500"):
        BackendClient(BASE_URL).verify_reference(Reference(index=1, raw_text="x", type="unparsed"))


@respx.mock
def test_keeps_the_orcid_ids_and_warnings_of_a_check() -> None:
    respx.post(f"{BASE_URL}/references/verify").respond(
        json={
            "checks": [
                {
                    "source": "ORCID",
                    "status": "found",
                    "warnings": ["First author is not among the authors."],
                    "record": {
                        "url": "https://orcid.org/0000-0002-1825-0097",
                        "title": "A study",
                        "author_orcids": ["0000-0002-1825-0097"],
                    },
                }
            ]
        }
    )

    result = BackendClient(BASE_URL).verify_reference(
        Reference(index=1, raw_text="Ge Z., 2014", type="journal")
    )

    check = result.checks[0]
    assert check.warnings == ["First author is not among the authors."]
    assert check.record is not None
    assert check.record.author_orcids == ["0000-0002-1825-0097"]


@respx.mock
def test_sends_the_chosen_sources_as_query_parameters() -> None:
    route = respx.post(f"{BASE_URL}/references/verify").respond(json={"checks": []})

    BackendClient(BASE_URL).verify_reference(
        Reference(index=1, raw_text="x", type="unparsed"), ["Crossref", "ORCID"]
    )

    assert route.calls.last.request.url.params.get_list("source") == ["Crossref", "ORCID"]


@respx.mock
def test_sends_no_source_parameter_when_none_are_chosen() -> None:
    route = respx.post(f"{BASE_URL}/references/verify").respond(json={"checks": []})

    BackendClient(BASE_URL).verify_reference(Reference(index=1, raw_text="x", type="unparsed"))

    assert "source" not in route.calls.last.request.url.params

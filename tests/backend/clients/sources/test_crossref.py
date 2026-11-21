import httpx
import pytest
import respx

from backend.clients.sources.crossref import CrossrefSource
from backend.core.exceptions import SourceError
from backend.schemas.reference import ParsedReference

URL = "https://crossref.test/works"

LIST_RESPONSE = {
    "status": "ok",
    "message": {
        "total-results": 2,
        "items": [
            {
                "DOI": "10.1093/mnras/stt1738",
                "title": ["Early disc accretion as the origin of <i>abundance</i> anomalies"],
                "author": [
                    {"given": "N.", "family": "Bastian", "affiliation": []},
                    {"given": "H. J. G. L. M.", "family": "Lamers"},
                ],
                "container-title": ["Monthly Notices of the Royal Astronomical Society"],
                "volume": "436",
                "page": "2398-2411",
                "issued": {"date-parts": [[2013, 10, 9]]},
            },
            {"DOI": "10.1/no-title", "title": []},
        ],
    },
}


def make_source(contact_email: str | None = None) -> CrossrefSource:
    return CrossrefSource(
        URL,
        timeout_seconds=5.0,
        min_interval_seconds=0.0,
        max_results=5,
        contact_email=contact_email,
    )


def reference(**fields: object) -> ParsedReference:
    return ParsedReference(raw_text="Bastian N., 2013, MNRAS, 436, 2398", **fields)


@respx.mock
async def test_returns_the_works_crossref_finds() -> None:
    respx.get(URL).respond(json=LIST_RESPONSE)

    result = await make_source().search(reference())

    [record] = result.records  # the entry without a title is skipped
    assert record.title == "Early disc accretion as the origin of abundance anomalies"
    assert record.authors == ["N. Bastian", "H. J. G. L. M. Lamers"]
    assert record.container == "Monthly Notices of the Royal Astronomical Society"
    assert (record.volume, record.page) == ("436", "2398-2411")
    assert record.published == "2013-10-09"
    assert record.doi == "10.1093/mnras/stt1738"
    assert record.url == "https://doi.org/10.1093/mnras/stt1738"
    [query] = result.queries
    assert query.status_code == 200


@respx.mock
async def test_searches_with_the_whole_citation_string() -> None:
    route = respx.get(URL).respond(json=LIST_RESPONSE)

    await make_source().search(reference())

    params = route.calls.last.request.url.params
    assert params["query.bibliographic"] == "Bastian N., 2013, MNRAS, 436, 2398"
    assert params["rows"] == "5"
    assert "mailto" not in params


@respx.mock
async def test_sends_the_contact_email_when_configured() -> None:
    route = respx.get(URL).respond(json=LIST_RESPONSE)

    await make_source("ops@example.org").search(reference())

    assert route.calls.last.request.url.params["mailto"] == "ops@example.org"


@respx.mock
async def test_decodes_html_entities_in_titles_and_journal_names() -> None:
    body = {
        "message": {
            "items": [
                {
                    "DOI": "10.1/x",
                    "title": ["Stars &amp; clusters"],
                    "container-title": ["Astronomy &amp; Astrophysics"],
                }
            ]
        }
    }
    respx.get(URL).respond(json=body)

    [record] = (await make_source().search(reference())).records

    assert (record.title, record.container) == ("Stars & clusters", "Astronomy & Astrophysics")


@respx.mock
async def test_uses_the_article_number_when_there_is_no_page() -> None:
    body = {
        "message": {
            "items": [{"DOI": "10.1/x", "title": ["T"], "volume": "616", "article-number": "A168"}]
        }
    }
    respx.get(URL).respond(json=body)

    [record] = (await make_source().search(reference())).records

    assert record.page == "A168"


@respx.mock
async def test_looks_up_a_work_directly_by_doi() -> None:
    route = respx.get(f"{URL}/10.1093/mnras/stt1738").respond(
        json={"message": LIST_RESPONSE["message"]["items"][0]}  # type: ignore[index]
    )

    result = await make_source().search(reference(doi="10.1093/mnras/stt1738"))

    assert route.called
    assert [r.doi for r in result.records] == ["10.1093/mnras/stt1738"]


@respx.mock
async def test_reports_no_candidates_for_an_unknown_doi() -> None:
    respx.get(f"{URL}/10.1/missing").respond(status_code=404, text="Resource not found.")

    result = await make_source().search(reference(doi="10.1/missing"))

    assert result.records == []
    assert result.queries[0].status_code == 404


@respx.mock
async def test_returns_nothing_when_crossref_finds_nothing() -> None:
    respx.get(URL).respond(json={"message": {"items": []}})

    assert (await make_source().search(reference())).records == []


@respx.mock
async def test_raises_when_crossref_returns_a_server_error() -> None:
    respx.get(URL).respond(status_code=503)

    with pytest.raises(SourceError, match="Crossref answered with HTTP 503"):
        await make_source().search(reference())


@respx.mock
async def test_raises_when_the_response_is_not_the_expected_json() -> None:
    respx.get(URL).respond(text="<html>oops")

    with pytest.raises(SourceError, match="unexpected format"):
        await make_source().search(reference())


@respx.mock
async def test_raises_when_crossref_is_unreachable() -> None:
    respx.get(URL).mock(side_effect=httpx.ConnectTimeout("slow"))

    with pytest.raises(SourceError, match="Crossref could not be reached"):
        await make_source().search(reference())


@pytest.mark.parametrize(
    ("candidate", "expected"),
    [
        (ParsedReference(raw_text="Smith J., 2020, MNRAS, 464, L36"), True),
        (ParsedReference(raw_text="", doi="10.1/x"), True),
        (ParsedReference(raw_text="   "), False),
    ],
)
def test_can_search_when_there_is_a_citation_or_a_doi(
    candidate: ParsedReference, expected: bool
) -> None:
    assert make_source().can_search(candidate) is expected


@respx.mock
async def test_returns_the_orcid_ids_of_the_authors_without_the_url() -> None:
    work = {
        "DOI": "10.1/x",
        "title": ["A study"],
        "author": [
            {"given": "N.", "family": "Bastian", "ORCID": "https://orcid.org/0000-0002-1825-0097"},
            {"given": "H.", "family": "Lamers", "ORCID": "not an orcid"},
            {"given": "A.", "family": "Other"},
        ],
    }
    respx.get(f"{URL}/10.1/x").respond(json={"message": work})

    result = await make_source().search(reference(doi="10.1/x"))

    assert result.records[0].author_orcids == ["0000-0002-1825-0097"]

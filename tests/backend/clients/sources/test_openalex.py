import httpx
import pytest
import respx

from backend.clients.sources.openalex import OpenAlexSource
from backend.core.exceptions import SourceError
from backend.schemas.reference import ParsedReference

URL = "https://openalex.test/works"

WORK = {
    "id": "https://openalex.org/W2326384754",
    "doi": "https://doi.org/10.1093/mnras/stu2391",
    "title": "Asteroseismic analysis of two <i>α</i>-enhanced stars &amp; more",
    "publication_date": "2014-12-17",
    "publication_year": 2014,
    "authorships": [
        {"author": {"display_name": "Zhishuai Ge"}},
        {"author": {"display_name": "S. L. Bi"}},
        {"author": {"display_name": None}},
    ],
    "primary_location": {"source": {"display_name": "Monthly Notices of the RAS"}},
    "biblio": {"volume": "447", "issue": "1", "first_page": "680", "last_page": "690"},
}
LIST_RESPONSE = {
    "meta": {"count": 2},
    "results": [WORK, {"id": "https://openalex.org/W1", "doi": None, "title": None}],
}


def make_source(contact_email: str | None = None, api_key: str | None = None) -> OpenAlexSource:
    return OpenAlexSource(
        URL,
        timeout_seconds=5.0,
        min_interval_seconds=0.0,
        max_results=5,
        contact_email=contact_email,
        api_key=api_key,
    )


def reference(**fields: object) -> ParsedReference:
    return ParsedReference(raw_text="Ge Z., 2014, MNRAS, 447, 680", **fields)


@respx.mock
async def test_returns_the_works_openalex_finds() -> None:
    respx.get(URL).respond(json=LIST_RESPONSE)

    result = await make_source().search(reference(title="Asteroseismic analysis"))

    [record] = result.records  # the work without a title is skipped
    assert record.title == "Asteroseismic analysis of two α-enhanced stars & more"
    assert record.authors == ["Zhishuai Ge", "S. L. Bi"]
    assert record.container == "Monthly Notices of the RAS"
    assert (record.volume, record.page) == ("447", "680-690")
    assert record.published == "2014-12-17"
    assert record.doi == "10.1093/mnras/stu2391"
    assert record.url == "https://doi.org/10.1093/mnras/stu2391"
    [query] = result.queries
    assert query.status_code == 200


@respx.mock
async def test_searches_by_title_only() -> None:
    route = respx.get(URL).respond(json=LIST_RESPONSE)

    await make_source().search(reference(title='Stars "and" clusters'))

    params = route.calls.last.request.url.params
    assert params["search.title"] == "Stars and clusters"
    assert params["per_page"] == "5"
    assert "mailto" not in params
    assert "api_key" not in params


@respx.mock
async def test_sends_the_contact_email_and_api_key_when_configured() -> None:
    route = respx.get(URL).respond(json=LIST_RESPONSE)

    await make_source("ops@example.org", "secret-key").search(reference(title="T"))

    params = route.calls.last.request.url.params
    assert (params["mailto"], params["api_key"]) == ("ops@example.org", "secret-key")


@respx.mock
async def test_hides_the_api_key_in_the_returned_exchange() -> None:
    respx.get(URL).respond(json=LIST_RESPONSE)

    result = await make_source(api_key="secret-key").search(reference(title="T"))

    assert "secret-key" not in result.queries[0].url
    assert "api_key=***" in result.queries[0].url


@respx.mock
async def test_falls_back_to_the_work_id_and_the_year_when_there_is_no_doi() -> None:
    work = {"id": "https://openalex.org/W9", "title": "T", "publication_year": 1999}
    respx.get(URL).respond(json={"results": [work]})

    [record] = (await make_source().search(reference(title="T"))).records

    assert (record.url, record.doi, record.published) == ("https://openalex.org/W9", None, "1999")
    assert (record.container, record.volume, record.page) == (None, None, None)


@respx.mock
async def test_looks_a_work_up_directly_by_doi() -> None:
    route = respx.get(f"{URL}/https://doi.org/10.1093/mnras/stu2391").respond(json=WORK)

    result = await make_source().search(reference(doi="https://doi.org/10.1093/mnras/stu2391"))

    assert route.called
    assert [r.doi for r in result.records] == ["10.1093/mnras/stu2391"]


@respx.mock
async def test_looks_an_arxiv_preprint_up_by_its_datacite_doi() -> None:
    work = {**WORK, "doi": "https://doi.org/10.48550/arxiv.1706.03762", "title": "Attention"}
    route = respx.get(f"{URL}/https://doi.org/10.48550/arXiv.1706.03762").respond(json=work)

    [record] = (await make_source().search(reference(arxiv_id="1706.03762v5"))).records

    assert route.called
    assert record.arxiv_id == "1706.03762"


@respx.mock
async def test_reports_no_candidates_for_an_unknown_doi() -> None:
    respx.get(f"{URL}/https://doi.org/10.1/missing").respond(
        status_code=404, json={"error": "Not Found"}
    )

    result = await make_source().search(reference(doi="10.1/missing"))

    assert result.records == []
    assert result.queries[0].status_code == 404


@respx.mock
async def test_returns_nothing_when_openalex_finds_nothing() -> None:
    respx.get(URL).respond(json={"results": []})

    assert (await make_source().search(reference(title="T"))).records == []


@pytest.mark.parametrize("status_code", [401, 429, 503])
@respx.mock
async def test_raises_when_openalex_answers_with_an_error(
    status_code: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_sleep(_: float) -> None:
        return None

    monkeypatch.setattr("backend.clients.sources.http.asyncio.sleep", fake_sleep)
    respx.get(URL).respond(status_code=status_code)

    with pytest.raises(SourceError, match=f"OpenAlex answered with HTTP {status_code}"):
        await make_source().search(reference(title="T"))


@respx.mock
async def test_raises_when_the_response_is_not_the_expected_json() -> None:
    respx.get(URL).respond(text="<html>oops")

    with pytest.raises(SourceError, match="unexpected format"):
        await make_source().search(reference(title="T"))


@respx.mock
async def test_raises_when_openalex_is_unreachable() -> None:
    respx.get(URL).mock(side_effect=httpx.ConnectTimeout("slow"))

    with pytest.raises(SourceError, match="OpenAlex could not be reached"):
        await make_source().search(reference(title="T"))


@pytest.mark.parametrize(
    ("candidate", "expected"),
    [
        (ParsedReference(raw_text="x", title="A title"), True),
        (ParsedReference(raw_text="x", doi="10.1/x"), True),
        (ParsedReference(raw_text="x", arxiv_id="1706.03762"), True),
        (ParsedReference(raw_text="Smith J., 2020, MNRAS, 464, L36"), False),
    ],
)
def test_can_search_when_there_is_a_title_a_doi_or_an_arxiv_id(
    candidate: ParsedReference, expected: bool
) -> None:
    assert make_source().can_search(candidate) is expected


@respx.mock
async def test_returns_the_orcid_ids_of_the_authors_without_the_url() -> None:
    work = {
        **WORK,
        "authorships": [
            {
                "author": {
                    "display_name": "Zhishuai Ge",
                    "orcid": "https://orcid.org/0000-0002-1825-0097",
                }
            },
            {"author": {"display_name": "S. L. Bi", "orcid": None}},
        ],
    }
    respx.get(URL).respond(json={"results": [work]})

    result = await make_source().search(reference(title="Asteroseismic analysis"))

    assert result.records[0].author_orcids == ["0000-0002-1825-0097"]

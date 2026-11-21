import httpx
import pytest
import respx

from backend.clients.sources.orcid import OrcidSource
from backend.core.exceptions import SourceError
from backend.schemas.reference import ParsedReference

BASE = "https://orcid.test/v3.0"
TOKEN_URL = "https://orcid.test/oauth/token"
DOI = "10.1038/nature14539"
ALICE = "0000-0002-1825-0097"
BOB = "0000-0001-5109-3700"


def search_response(*ids: str) -> dict[str, object]:
    return {
        "result": [{"orcid-identifier": {"uri": f"https://orcid.org/{i}", "path": i}} for i in ids]
        or None,
        "num-found": len(ids),
    }


def summary(
    put_code: int, title: str | None, doi: str | None, relationship: str = "self"
) -> dict[str, object]:
    external_ids = [{"external-id-type": "eid", "external-id-value": "2-s2.0-1"}]
    if doi:
        external_ids.append({"external-id-type": "doi", "external-id-value": doi})
    return {
        "put-code": put_code,
        "title": {"title": {"value": title}} if title else None,
        "external-ids": {"external-id": external_ids},
    }


def works_response(*summaries: dict[str, object]) -> dict[str, object]:
    return {"group": [{"work-summary": [s]} for s in summaries]}


DETAIL = {
    "title": {"title": {"value": "Deep learning"}},
    "journal-title": {"value": "Nature"},
    "publication-date": {"year": {"value": "2015"}, "month": {"value": "5"}, "day": None},
    "contributors": {
        "contributor": [
            {"credit-name": {"value": "Lecun, Y."}, "contributor-orcid": None},
            {
                "credit-name": {"value": "Bengio, Y."},
                "contributor-orcid": {"path": "0000-0002-9322-3515"},
            },
            {"credit-name": None, "contributor-orcid": None},
        ]
    },
}


def make_source(
    client_id: str | None = None, client_secret: str | None = None, max_results: int = 3
) -> OrcidSource:
    return OrcidSource(
        BASE,
        TOKEN_URL,
        timeout_seconds=5.0,
        min_interval_seconds=0.0,
        max_results=max_results,
        title_match_threshold=0.9,
        client_id=client_id,
        client_secret=client_secret,
    )


def reference(**fields: object) -> ParsedReference:
    return ParsedReference(raw_text="LeCun Y., 2015, Nature, 521, 436", **fields)


def mock_work(orcid_id: str = ALICE, put_code: int = 7, doi: str | None = DOI) -> None:
    respx.get(f"{BASE}/{orcid_id}/works").respond(
        json=works_response(
            summary(1, "Other work", "10.1/other"), summary(put_code, "Deep learning", doi)
        )
    )
    respx.get(f"{BASE}/{orcid_id}/work/{put_code}").respond(json=DETAIL)


@respx.mock
async def test_finds_a_work_by_doi_in_the_profiles_that_hold_it() -> None:
    search = respx.get(f"{BASE}/search/").respond(json=search_response(ALICE, BOB))
    mock_work()

    result = await make_source().search(reference(doi=DOI))

    [record] = result.records
    assert record.source == "ORCID"
    assert record.title == "Deep learning"
    assert record.doi == DOI
    assert record.authors == ["Y. Lecun", "Y. Bengio"]  # "Family, Given" turned around
    assert record.container == "Nature"
    assert record.published == "2015-05"
    assert record.url == f"https://orcid.org/{ALICE}"
    # Everybody who holds the work, plus the authors ORCID itself knows.
    assert record.author_orcids == [ALICE, BOB, "0000-0002-9322-3515"]
    params = search.calls.last.request.url.params
    assert params["q"] == f'doi-self:"{DOI}"'
    assert params["rows"] == "3"
    assert len(result.queries) == 3  # search, works, work


@respx.mock
async def test_strips_the_doi_url_prefix_before_searching() -> None:
    search = respx.get(f"{BASE}/search/").respond(json=search_response())

    await make_source().search(reference(doi=f"https://doi.org/{DOI}"))

    assert search.calls.last.request.url.params["q"] == f'doi-self:"{DOI}"'


@respx.mock
async def test_reports_no_candidates_when_nobody_holds_the_work() -> None:
    respx.get(f"{BASE}/search/").respond(json=search_response())

    result = await make_source().search(reference(doi="10.9999/nope"))

    assert result.records == []
    [query] = result.queries
    assert query.status_code == 200


@respx.mock
async def test_skips_a_profile_that_does_not_list_the_doi_after_all() -> None:
    respx.get(f"{BASE}/search/").respond(json=search_response(ALICE, BOB))
    respx.get(f"{BASE}/{ALICE}/works").respond(json=works_response(summary(1, "X", "10.1/x")))
    mock_work(BOB)

    result = await make_source().search(reference(doi=DOI.upper()))  # DOIs ignore case

    [record] = result.records
    assert record.url == f"https://orcid.org/{BOB}"


@respx.mock
async def test_ignores_the_title_when_the_doi_is_known() -> None:
    search = respx.get(f"{BASE}/search/").respond(json=search_response())

    await make_source().search(reference(doi=DOI, title="Deep learning"))

    assert search.calls.last.request.url.params["q"].startswith("doi-self:")


@respx.mock
async def test_searches_by_title_as_an_escaped_phrase_when_there_is_no_doi() -> None:
    search = respx.get(f"{BASE}/search/").respond(json=search_response(ALICE))
    mock_work(ALICE)

    result = await make_source().search(reference(title='Deep "learning"'))

    assert search.calls.last.request.url.params["q"] == 'work-titles:"Deep \\"learning\\""'
    assert [r.url for r in result.records] == [f"https://orcid.org/{ALICE}"]


@respx.mock
async def test_title_search_returns_only_works_with_a_similar_title() -> None:
    respx.get(f"{BASE}/search/").respond(json=search_response(ALICE, BOB))
    mock_work(ALICE)
    respx.get(f"{BASE}/{BOB}/works").respond(json=works_response(summary(1, "Unrelated", None)))

    result = await make_source().search(reference(title="Deep learning"))

    [record] = result.records
    assert record.author_orcids == [ALICE, "0000-0002-9322-3515"]


@respx.mock
async def test_skips_a_work_without_a_title() -> None:
    respx.get(f"{BASE}/search/").respond(json=search_response(ALICE))
    respx.get(f"{BASE}/{ALICE}/works").respond(json=works_response(summary(7, None, DOI)))
    respx.get(f"{BASE}/{ALICE}/work/7").respond(json=DETAIL)

    result = await make_source().search(reference(doi=DOI))

    assert result.records == []


@respx.mock
async def test_stays_anonymous_without_credentials() -> None:
    search = respx.get(f"{BASE}/search/").respond(json=search_response())
    token = respx.post(TOKEN_URL).respond(json={"access_token": "t"})

    await make_source().search(reference(doi=DOI))
    await make_source(client_id="id-only").search(reference(doi=DOI))  # needs both

    assert not token.called
    assert "authorization" not in search.calls.last.request.headers
    assert search.calls.last.request.headers["accept"] == "application/json"


@respx.mock
async def test_sends_a_bearer_token_fetched_once_when_credentials_are_configured() -> None:
    token = respx.post(TOKEN_URL).respond(json={"access_token": "tok-1", "scope": "/read-public"})
    search = respx.get(f"{BASE}/search/").respond(json=search_response())
    source = make_source("client-id", "client-secret")

    await source.search(reference(doi=DOI))
    await source.search(reference(doi="10.1/other"))

    assert token.call_count == 1
    form = token.calls.last.request.content.decode()
    assert "grant_type=client_credentials" in form
    assert "scope=%2Fread-public" in form
    assert search.calls.last.request.headers["authorization"] == "Bearer tok-1"


@respx.mock
async def test_keeps_the_secret_and_token_out_of_the_returned_exchanges() -> None:
    respx.post(TOKEN_URL).respond(json={"access_token": "tok-1"})
    respx.get(f"{BASE}/search/").respond(json=search_response())

    result = await make_source("client-id", "client-secret").search(reference(doi=DOI))

    shown = " ".join(f"{q.url} {q.response_body}" for q in result.queries)
    assert "client-secret" not in shown
    assert "tok-1" not in shown


@pytest.mark.parametrize("status_code", [400, 401])
@respx.mock
async def test_raises_when_orcid_rejects_the_credentials(status_code: int) -> None:
    respx.post(TOKEN_URL).respond(status_code=status_code, json={"error": "invalid_client"})

    with pytest.raises(SourceError, match="rejected the configured API credentials"):
        await make_source("client-id", "wrong").search(reference(doi=DOI))


@respx.mock
async def test_raises_when_the_token_endpoint_is_unreachable() -> None:
    respx.post(TOKEN_URL).mock(side_effect=httpx.ConnectTimeout("slow"))

    with pytest.raises(SourceError, match="ORCID could not be reached"):
        await make_source("client-id", "client-secret").search(reference(doi=DOI))


@respx.mock
async def test_shortens_the_stored_works_listing() -> None:
    respx.get(f"{BASE}/search/").respond(json=search_response(ALICE))
    many = works_response(
        summary(7, "Deep learning", DOI),
        *[summary(i, f"Work {i}", f"10.1/{i}") for i in range(300)],
    )
    respx.get(f"{BASE}/{ALICE}/works").respond(json=many)
    respx.get(f"{BASE}/{ALICE}/work/7").respond(json=DETAIL)

    result = await make_source().search(reference(doi=DOI))

    works_query = result.queries[1]
    assert len(works_query.response_body) < 2200
    assert "truncated" in works_query.response_body
    assert result.records  # the full body was still parsed


@respx.mock
async def test_does_not_cache_the_works_listing() -> None:
    respx.get(f"{BASE}/search/").respond(json=search_response(ALICE))
    works = respx.get(f"{BASE}/{ALICE}/works").respond(
        json=works_response(summary(7, "Deep learning", DOI))
    )
    respx.get(f"{BASE}/{ALICE}/work/7").respond(json=DETAIL)
    source = make_source()

    await source.search(reference(doi=DOI))
    await source.search(reference(doi=DOI))

    assert works.call_count == 2


@pytest.mark.parametrize("status_code", [401, 429, 503])
@respx.mock
async def test_raises_when_orcid_answers_with_an_error(
    status_code: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_sleep(_: float) -> None:
        return None

    monkeypatch.setattr("backend.clients.sources.http.asyncio.sleep", fake_sleep)
    respx.get(f"{BASE}/search/").respond(status_code=status_code)

    with pytest.raises(SourceError, match=f"ORCID answered with HTTP {status_code}"):
        await make_source().search(reference(doi=DOI))


@respx.mock
async def test_raises_when_the_response_is_not_the_expected_json() -> None:
    respx.get(f"{BASE}/search/").respond(text="<html>oops")

    with pytest.raises(SourceError, match="unexpected format"):
        await make_source().search(reference(doi=DOI))


@respx.mock
async def test_raises_when_orcid_is_unreachable() -> None:
    respx.get(f"{BASE}/search/").mock(side_effect=httpx.ConnectTimeout("slow"))

    with pytest.raises(SourceError, match="ORCID could not be reached"):
        await make_source().search(reference(doi=DOI))


@respx.mock
async def test_ignores_a_malformed_orcid_id_in_the_search_result() -> None:
    respx.get(f"{BASE}/search/").respond(json=search_response("../../admin", ALICE))
    mock_work()

    result = await make_source().search(reference(doi=DOI))

    assert [r.url for r in result.records] == [f"https://orcid.org/{ALICE}"]


@pytest.mark.parametrize(
    ("candidate", "expected"),
    [
        (ParsedReference(raw_text="x", title="A title"), True),
        (ParsedReference(raw_text="x", doi="10.1/x"), True),
        (ParsedReference(raw_text="x", arxiv_id="1706.03762"), False),
        (ParsedReference(raw_text="Smith J., 2020, MNRAS, 464, L36"), False),
    ],
)
def test_can_search_when_there_is_a_doi_or_a_title(
    candidate: ParsedReference, expected: bool
) -> None:
    assert make_source().can_search(candidate) is expected

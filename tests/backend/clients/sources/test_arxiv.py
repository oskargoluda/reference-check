import time

import httpx
import pytest
import respx

from backend.clients.sources.arxiv import ArxivSource
from backend.core.exceptions import SourceError
from backend.schemas.reference import Author, ParsedReference

URL = "https://arxiv.test/api/query"

FOUND_FEED = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"
      xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/"
      xmlns:arxiv="http://arxiv.org/schemas/atom">
  <opensearch:totalResults>1</opensearch:totalResults>
  <entry>
    <id>http://arxiv.org/abs/2301.12345v2</id>
    <title>A study
      of globular clusters</title>
    <author><name>F. I. Aros</name></author>
    <author><name>E. Vesperini</name></author>
    <published>2023-01-29T18:00:00Z</published>
    <arxiv:journal_ref>MNRAS, 525, 3136</arxiv:journal_ref>
  </entry>
</feed>"""

EMPTY_FEED = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom"
      xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/">
  <opensearch:totalResults>0</opensearch:totalResults>
</feed>"""

ERROR_FEED = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/api/errors#incorrect_id_format_for_1234</id>
    <title>Error</title>
  </entry>
</feed>"""


def make_source(min_interval: float = 0.0) -> ArxivSource:
    return ArxivSource(URL, timeout_seconds=5.0, min_interval_seconds=min_interval, max_results=5)


def title_reference() -> ParsedReference:
    return ParsedReference(raw_text="x", title="A study of globular clusters")


def journal_reference() -> ParsedReference:
    return ParsedReference(
        raw_text="Aros F. I., 2023, MNRAS, 525, 3136",
        authors=[Author(raw="Aros F. I.", surname="Aros")],
        journal="MNRAS",
    )


@respx.mock
async def test_returns_the_record_when_arxiv_finds_the_work() -> None:
    respx.get(URL).respond(text=FOUND_FEED)

    result = await make_source().search(ParsedReference(raw_text="x", arxiv_id="2301.12345"))

    assert len(result.records) == 1
    record = result.records[0]
    assert record.title == "A study of globular clusters"
    assert record.authors == ["F. I. Aros", "E. Vesperini"]
    assert record.published == "2023-01-29T18:00:00Z"
    assert record.journal_ref == "MNRAS, 525, 3136"
    assert record.arxiv_id == "2301.12345"
    assert record.url == "http://arxiv.org/abs/2301.12345v2"
    [query] = result.queries
    assert query.url.startswith(f"{URL}?") and "id_list=2301.12345" in query.url
    assert (query.status_code, query.response_body) == (200, FOUND_FEED)


@respx.mock
async def test_returns_nothing_when_arxiv_reports_zero_results() -> None:
    respx.get(URL).respond(text=EMPTY_FEED)

    assert (await make_source().search(title_reference())).records == []


@respx.mock
async def test_returns_nothing_when_arxiv_answers_with_an_error_entry() -> None:
    respx.get(URL).respond(text=ERROR_FEED)

    result = await make_source().search(ParsedReference(raw_text="x", arxiv_id="1234.5678"))

    assert result.records == []


@respx.mock
async def test_looks_up_by_id_without_the_version_suffix() -> None:
    route = respx.get(URL).respond(text=FOUND_FEED)

    await make_source().search(ParsedReference(raw_text="x", arxiv_id="2301.12345v3"))

    assert route.calls.last.request.url.params["id_list"] == "2301.12345"


@respx.mock
async def test_searches_by_title_when_there_is_no_arxiv_id() -> None:
    route = respx.get(URL).respond(text=FOUND_FEED)

    await make_source().search(ParsedReference(raw_text="x", title='The "Big" Survey'))

    assert route.calls.last.request.url.params["search_query"] == 'ti:"The Big Survey"'


@respx.mock
async def test_answers_a_repeated_lookup_from_the_cache() -> None:
    route = respx.get(URL).respond(text=FOUND_FEED)
    source = make_source()

    await source.search(title_reference())
    await source.search(title_reference())

    assert route.call_count == 1


@respx.mock
async def test_raises_when_arxiv_returns_a_server_error() -> None:
    respx.get(URL).respond(status_code=503)

    with pytest.raises(SourceError, match="503"):
        await make_source().search(title_reference())


@respx.mock
async def test_raises_when_the_response_is_not_xml() -> None:
    respx.get(URL).respond(text="<html>oops")

    with pytest.raises(SourceError, match="XML"):
        await make_source().search(title_reference())


@respx.mock
async def test_raises_when_arxiv_is_unreachable() -> None:
    respx.get(URL).mock(side_effect=httpx.ConnectTimeout("slow"))

    with pytest.raises(SourceError, match="could not be reached"):
        await make_source().search(title_reference())


@respx.mock
async def test_retries_once_after_rate_limiting(monkeypatch: pytest.MonkeyPatch) -> None:
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr("backend.clients.sources.http.asyncio.sleep", fake_sleep)
    route = respx.get(URL).mock(
        side_effect=[httpx.Response(429), httpx.Response(200, text=FOUND_FEED)]
    )

    result = await make_source().search(title_reference())

    assert len(result.records) == 1
    assert route.call_count == 2
    assert sleeps


@respx.mock
async def test_gives_up_when_rate_limiting_persists(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_sleep(seconds: float) -> None:
        return None

    monkeypatch.setattr("backend.clients.sources.http.asyncio.sleep", fake_sleep)
    respx.get(URL).respond(status_code=429)

    with pytest.raises(SourceError, match="429"):
        await make_source().search(title_reference())


@respx.mock
async def test_waits_between_consecutive_requests() -> None:
    respx.get(URL).respond(text=EMPTY_FEED)
    source = make_source(min_interval=0.2)

    started = time.monotonic()
    await source.search(ParsedReference(raw_text="x", arxiv_id="2301.00001"))
    await source.search(ParsedReference(raw_text="x", arxiv_id="2301.00002"))

    assert time.monotonic() - started >= 0.2


@pytest.mark.parametrize(
    ("reference", "expected"),
    [
        (ParsedReference(raw_text="x", arxiv_id="2301.12345"), True),
        (ParsedReference(raw_text="x", title="Some title"), True),
        (journal_reference(), False),
        (ParsedReference(raw_text="x"), False),
    ],
)
def test_can_search_only_with_enough_data(reference: ParsedReference, expected: bool) -> None:
    assert make_source().can_search(reference) is expected

from backend.core.exceptions import SourceError
from backend.schemas.reference import Author, ParsedReference
from backend.schemas.verification import SearchResult, SourceQuery, SourceRecord, SourceStatus
from backend.services.reference_verification_service import ReferenceVerificationService

QUERY = SourceQuery(url="http://x/?q=1", status_code=200, response_body="<feed/>")


class FakeSource:
    def __init__(
        self,
        name: str,
        records: list[SourceRecord] | None = None,
        *,
        searchable: bool = True,
        error: SourceError | None = None,
    ) -> None:
        self.name = name
        self._records = records or []
        self._searchable = searchable
        self._error = error

    def can_search(self, reference: ParsedReference) -> bool:
        return self._searchable

    async def search(self, reference: ParsedReference) -> SearchResult:
        if self._error:
            raise self._error
        return SearchResult(records=self._records, queries=[QUERY])


REFERENCE = ParsedReference(raw_text="x", title="A study of globular clusters")
RECORD = SourceRecord(source="Fake", url="http://x/1", title="A study of globular clusters")


def make_service(*sources: FakeSource) -> ReferenceVerificationService:
    return ReferenceVerificationService(
        sources, title_match_threshold=0.9, llm_check_max_found_sources=1
    )


async def test_reports_found_with_the_matching_record() -> None:
    result = await make_service(FakeSource("Fake", [RECORD])).verify(REFERENCE)

    [check] = result.checks
    assert (check.source, check.status, check.record) == ("Fake", SourceStatus.FOUND, RECORD)
    assert check.queries == [QUERY]


async def test_reports_not_found_when_no_candidate_matches() -> None:
    other = RECORD.model_copy(update={"title": "Something else entirely"})

    result = await make_service(FakeSource("Fake", [other])).verify(REFERENCE)

    assert result.checks[0].status is SourceStatus.NOT_FOUND
    assert result.checks[0].queries == [QUERY]


async def test_reports_not_found_when_the_source_has_no_candidates() -> None:
    result = await make_service(FakeSource("Fake", [])).verify(REFERENCE)

    assert result.checks[0].status is SourceStatus.NOT_FOUND


async def test_reports_insufficient_data_without_searching() -> None:
    source = FakeSource("Fake", [RECORD], searchable=False)

    result = await make_service(source).verify(REFERENCE)

    assert result.checks[0].status is SourceStatus.INSUFFICIENT_DATA


async def test_one_failing_source_does_not_hide_the_others() -> None:
    failing = FakeSource("Broken", error=SourceError("arXiv could not be reached."))
    working = FakeSource("Fake", [RECORD])

    result = await make_service(failing, working).verify(REFERENCE)

    assert [(c.source, c.status) for c in result.checks] == [
        ("Broken", SourceStatus.ERROR),
        ("Fake", SourceStatus.FOUND),
    ]
    assert result.checks[0].message == "arXiv could not be reached."


class RecordingSource(FakeSource):
    def __init__(self, name: str, records: list[SourceRecord] | None = None) -> None:
        super().__init__(name, records)
        self.seen: list[ParsedReference] = []

    async def search(self, reference: ParsedReference) -> SearchResult:
        self.seen.append(reference)
        return await super().search(reference)


async def test_a_later_source_receives_the_title_and_doi_found_by_an_earlier_one() -> None:
    reference = ParsedReference(
        raw_text="Aros F. I., 2023, MNRAS, 525, 3136",
        authors=[Author(raw="Aros F. I.", surname="Aros")],
        volume="525",
        page="3136",
    )
    first = SourceRecord(
        source="First",
        url="http://x/1",
        title="A study of globular clusters",
        authors=["Francesca Aros"],
        doi="10.1/abc",
        volume="525",
        page="3136-3150",
    )
    second = RecordingSource("Second")

    result = await make_service(FakeSource("First", [first]), second).verify(reference)

    assert [check.source for check in result.checks] == ["First", "Second"]
    assert result.checks[0].status is SourceStatus.FOUND
    [seen] = second.seen
    assert (seen.title, seen.doi) == ("A study of globular clusters", "10.1/abc")


async def test_does_not_overwrite_a_title_the_reference_already_has() -> None:
    first = RECORD.model_copy(update={"title": "A study of globular clusters (extended)"})
    second = RecordingSource("Second")

    await make_service(FakeSource("First", [first]), second).verify(REFERENCE.model_copy())

    assert second.seen[0].title == "A study of globular clusters"


async def test_a_later_source_gets_the_original_reference_when_nothing_was_found() -> None:
    second = RecordingSource("Second")
    reference = ParsedReference(raw_text="x")

    await make_service(FakeSource("First", []), second).verify(reference)

    assert second.seen == [reference]


async def test_warns_when_a_found_record_has_other_authors_than_the_reference() -> None:
    reference = REFERENCE.model_copy(update={"authors": [Author(raw="Smith J.", surname="Smith")]})
    record = RECORD.model_copy(update={"authors": ["F. I. Aros"]})

    result = await make_service(FakeSource("Fake", [record])).verify(reference)

    [check] = result.checks
    assert check.status is SourceStatus.FOUND  # a warning, not a verdict
    assert len(check.warnings) == 1
    assert "Smith" in check.warnings[0]


async def test_does_not_warn_when_the_authors_agree() -> None:
    reference = REFERENCE.model_copy(update={"authors": [Author(raw="Aros F.", surname="Aros")]})
    record = RECORD.model_copy(update={"authors": ["F. I. Aros"]})

    result = await make_service(FakeSource("Fake", [record])).verify(reference)

    assert result.checks[0].warnings == []


async def test_only_checks_the_named_sources() -> None:
    first = RecordingSource("First", [RECORD])
    second = RecordingSource("Second", [RECORD])

    result = await make_service(first, second).verify(REFERENCE, only={"Second"})

    assert [check.source for check in result.checks] == ["Second"]
    assert (first.seen, len(second.seen)) == ([], 1)


async def test_checks_every_source_when_none_are_named() -> None:
    result = await make_service(FakeSource("A", [RECORD]), FakeSource("B", [RECORD])).verify(
        REFERENCE
    )

    assert [check.source for check in result.checks] == ["A", "B"]


async def test_a_source_that_was_left_out_does_not_count_as_found() -> None:
    service = make_service(FakeSource("A", [RECORD]), FakeSource("B", [RECORD]))

    full = await service.verify(REFERENCE)
    partial = await service.verify(REFERENCE, only={"A"})

    # Two sources found it (LLM limit is 1); one source alone is not enough to settle it.
    assert (full.needs_llm_check, partial.needs_llm_check) == (False, True)


def test_lists_the_names_of_its_sources_in_order() -> None:
    assert make_service(FakeSource("A"), FakeSource("B")).source_names == ["A", "B"]

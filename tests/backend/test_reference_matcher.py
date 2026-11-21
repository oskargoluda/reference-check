from backend.schemas.reference import Author, ParsedReference
from backend.schemas.verification import SourceRecord
from backend.services.reference_matcher import author_mismatch, find_match

THRESHOLD = 0.9


def record(**overrides: object) -> SourceRecord:
    fields: dict[str, object] = {
        "source": "arXiv",
        "url": "http://arxiv.org/abs/2301.12345v1",
        "title": "A study of globular clusters",
        "authors": ["F. I. Aros", "E. Vesperini"],
        "published": "2023-01-29T18:00:00Z",
        "journal_ref": "MNRAS, 525, 3136",
        "arxiv_id": "2301.12345",
        "doi": "10.1093/mnras/stad123",
        "volume": "525",
        "page": "3136-3150",
    }
    return SourceRecord(**{**fields, **overrides})


def journal_reference(**overrides: object) -> ParsedReference:
    fields: dict[str, object] = {
        "raw_text": "Aros F. I., 2023, MNRAS, 525, 3136",
        "authors": [Author(raw="Aros F. I.", surname="Aros")],
        "year": "2023",
        "journal": "MNRAS",
        "volume": "525",
        "page": "3136",
    }
    return ParsedReference(**{**fields, **overrides})


def test_matches_by_arxiv_id() -> None:
    reference = ParsedReference(raw_text="x", arxiv_id="2301.12345v2")

    assert find_match(reference, [record()], THRESHOLD) is not None


def test_matches_a_similar_title_ignoring_case_and_punctuation() -> None:
    reference = ParsedReference(raw_text="x", title="A Study of Globular Clusters.", year="2023")

    assert find_match(reference, [record()], THRESHOLD) is not None


def test_rejects_a_different_title() -> None:
    reference = ParsedReference(raw_text="x", title="Dark matter halos at high redshift")

    assert find_match(reference, [record()], THRESHOLD) is None


def test_picks_the_most_similar_title_among_candidates() -> None:
    reference = ParsedReference(raw_text="x", title="A study of globular clusters")
    other = record(title="A study of globular cluster", url="http://arxiv.org/abs/1")

    assert find_match(reference, [other, record()], 0.8) == record()


def test_matches_author_journal_volume_and_page() -> None:
    assert find_match(journal_reference(), [record()], THRESHOLD) is not None


def test_ignores_accents_in_the_author_surname() -> None:
    reference = journal_reference(authors=[Author(raw="Árós F.", surname="Árós")])

    assert find_match(reference, [record()], THRESHOLD) is not None


def test_rejects_a_different_volume() -> None:
    assert find_match(journal_reference(volume="400"), [record()], THRESHOLD) is None


def test_rejects_a_different_author() -> None:
    reference = journal_reference(authors=[Author(raw="Smith J.", surname="Smith")])

    assert find_match(reference, [record()], THRESHOLD) is None


def test_rejects_a_record_without_volume_and_page() -> None:
    assert find_match(journal_reference(), [record(volume=None, page=None)], THRESHOLD) is None


def test_rejects_author_and_year_alone_without_volume_or_page() -> None:
    reference = journal_reference(raw_text="Aros F. I., 2023, MNRAS", volume=None, page=None)

    assert find_match(reference, [record()], THRESHOLD) is None


def test_compares_the_first_page_of_a_page_range() -> None:
    reference = journal_reference(authors=[Author(raw="Askar A.", surname="Askar")], page="L36")
    candidate = record(authors=["Abbas Askar"], volume="525", page="L36-L40")

    assert find_match(reference, [candidate], THRESHOLD) is not None


def test_rejects_a_different_page() -> None:
    assert find_match(journal_reference(page="1"), [record()], THRESHOLD) is None


def test_matches_by_doi_ignoring_case_and_trailing_punctuation() -> None:
    reference = ParsedReference(raw_text="x", doi="10.1093/MNRAS/stad123.")

    assert find_match(reference, [record()], THRESHOLD) is not None


def test_rejects_a_different_doi() -> None:
    reference = ParsedReference(raw_text="x", doi="10.1/other")

    assert find_match(reference, [record()], THRESHOLD) is None


def test_matches_an_unparsed_citation_containing_author_volume_and_first_page() -> None:
    reference = ParsedReference(raw_text="Aros, F. I., et al. 2023, MNRAS, 525, 3136")

    assert find_match(reference, [record()], THRESHOLD) is not None


def test_rejects_an_unparsed_citation_with_another_first_page() -> None:
    reference = ParsedReference(raw_text="Aros, F. I., et al. 2023, MNRAS, 525, 3137")

    assert find_match(reference, [record()], THRESHOLD) is None


UNPARSED = (
    "G. Bremer, N. Stein, and M. Lappe. Predicting future position from natural walking and "
    "eye movements with machine learning. In 2021 IEEE AIVR, pp. 19-28."
)
BREMER = record(
    title="Predicting Future Position From Natural Walking and Eye Movements with Machine Learning",
    authors=["Gerd Bremer", "Niklas Stein", "Markus Lappe"],
    published="2021-11",
    arxiv_id=None,
    doi=None,
    volume=None,
    page=None,
)


def test_matches_an_unparsed_reference_that_contains_the_title_and_the_author() -> None:
    reference = ParsedReference(raw_text=UNPARSED)

    assert find_match(reference, [BREMER], THRESHOLD) is not None


def test_rejects_a_record_whose_title_is_not_in_the_unparsed_text() -> None:
    reference = ParsedReference(raw_text="Tobii Ocumen. https://developer.tobii.com/xr/. 2024.")

    assert find_match(reference, [BREMER], THRESHOLD) is None


def test_rejects_an_unparsed_match_by_a_different_author() -> None:
    reference = ParsedReference(raw_text=UNPARSED.replace("Bremer", "Miller"))

    assert find_match(reference, [BREMER], THRESHOLD) is None


def test_does_not_match_a_short_title_found_inside_the_text() -> None:
    reference = ParsedReference(raw_text="Preface to the proceedings. Bremer G., 2021.")

    assert (
        find_match(reference, [record(title="Preface", authors=["G. Bremer"])], THRESHOLD) is None
    )


def test_accepts_a_preprint_that_predates_the_journal_paper() -> None:
    reference = journal_reference(year="2025")

    assert find_match(reference, [record()], THRESHOLD) is not None


def test_rejects_a_preprint_posted_long_after_the_cited_year() -> None:
    reference = journal_reference(year="2019")

    assert find_match(reference, [record()], THRESHOLD) is None


def test_returns_none_without_candidates() -> None:
    assert find_match(journal_reference(), [], THRESHOLD) is None


def test_matches_an_unparsed_reference_with_a_hyphenated_surname() -> None:
    reference = ParsedReference(
        raw_text="B. David-John, C. Peacock. Towards gaze-based prediction of the intent to "
        "interact in virtual reality. In ACM symposium, pp. 1-7, 2021."
    )
    candidate = record(
        title="Towards gaze-based prediction of the intent to interact in virtual reality",
        authors=["Brendan David-John", "Candace Peacock"],
        published="2021-05-25",
        arxiv_id=None,
        doi=None,
        volume=None,
        page=None,
    )

    assert find_match(reference, [candidate], THRESHOLD) is not None


def test_author_mismatch_is_silent_when_the_first_author_is_listed() -> None:
    assert (
        author_mismatch(journal_reference(), record(authors=["E. Vesperini", "F. I. Aros"])) is None
    )


def test_author_mismatch_ignores_case_and_accents() -> None:
    reference = journal_reference(authors=[Author(raw="Šimon J.", surname="Šimon")])

    assert author_mismatch(reference, record(authors=["Jan SIMON"])) is None


def test_author_mismatch_warns_when_the_first_author_is_not_listed() -> None:
    reference = journal_reference(authors=[Author(raw="Smith J.", surname="Smith")])

    warning = author_mismatch(reference, record())

    assert warning is not None
    assert "Smith" in warning


def test_author_mismatch_is_silent_when_either_side_has_no_authors() -> None:
    assert author_mismatch(journal_reference(authors=[]), record()) is None
    assert author_mismatch(journal_reference(), record(authors=[])) is None

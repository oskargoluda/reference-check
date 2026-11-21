from backend.api.deps import _get_sources


def test_crossref_is_queried_first_and_orcid_last() -> None:
    assert [source.name for source in _get_sources()] == [
        "Crossref",
        "OpenAlex",
        "arXiv",
        "ORCID",
    ]

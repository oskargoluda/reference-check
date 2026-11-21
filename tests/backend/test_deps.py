from backend.api.deps import _get_sources


def test_crossref_is_queried_first_and_orcid_last() -> None:
    # Crossref recovers the title and DOI the later sources need, so the order is part of the
    # behaviour. ORCID needs the DOI, so it comes after Crossref.
    assert [source.name for source in _get_sources()] == [
        "Crossref",
        "OpenAlex",
        "arXiv",
        "ORCID",
    ]

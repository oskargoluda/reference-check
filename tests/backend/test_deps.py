from backend.api.deps import _get_sources


def test_crossref_is_queried_first_and_arxiv_last() -> None:
    # Crossref recovers the title OpenAlex and arXiv need, so the order is part of the behaviour.
    assert [source.name for source in _get_sources()] == ["Crossref", "OpenAlex", "arXiv"]

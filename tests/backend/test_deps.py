from backend.api.deps import _get_sources


def test_crossref_is_queried_before_arxiv() -> None:
    # Crossref recovers the title that arXiv needs, so the order is part of the behaviour.
    assert [source.name for source in _get_sources()] == ["Crossref", "arXiv"]

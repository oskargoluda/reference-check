import pytest

from backend.clients.sources.identifiers import bare_orcid_id, bare_orcid_ids


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("https://orcid.org/0000-0002-1825-0097", "0000-0002-1825-0097"),
        ("http://orcid.org/0000-0002-1694-233x", "0000-0002-1694-233X"),
        ("0000-0002-1825-0097", "0000-0002-1825-0097"),
        ("not an orcid", None),
        ("", None),
        (None, None),
    ],
)
def test_extracts_the_bare_orcid_id(value: str | None, expected: str | None) -> None:
    assert bare_orcid_id(value) == expected


def test_keeps_valid_ids_once_in_their_original_order() -> None:
    ids = bare_orcid_ids(
        ["https://orcid.org/0000-0001-5109-3700", None, "junk", "0000-0001-5109-3700"]
    )

    assert ids == ["0000-0001-5109-3700"]

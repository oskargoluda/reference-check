import pytest

from backend.services.author_parsing import parse_authors, parse_organisation


def surnames(text: str) -> tuple[list[str | None], bool] | None:
    parsed = parse_authors(text)
    if parsed is None:
        return None
    authors, et_al = parsed
    return [author.surname for author in authors], et_al


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Anderson, J., Piotto, G., King, I. R., et al.", (["Anderson", "Piotto", "King"], True)),
        ("Baraffe, I. & Chabrier, G.", (["Baraffe", "Chabrier"], False)),
        ("Feiden, G. A., Skidmore, K., & Jao, W.-C.", (["Feiden", "Skidmore", "Jao"], False)),
        ("van Saders, J. L. & Pinsonneault, M. H.", (["van Saders", "Pinsonneault"], False)),
        ("Toole, A.A. & Kuchler, F.", (["Toole", "Kuchler"], False)),
        (
            "Tönnies, T., Brinks, R., ... & Imperatore, G.",
            (["Tönnies", "Brinks", "Imperatore"], True),
        ),
        (
            "Elcombe, C. S., Evans, Neil P. & and Bellingham, M.",
            (["Elcombe", "Evans", "Bellingham"], False),
        ),
        ("Treffert D. A.", (["Treffert"], False)),
        ("Mozaffarian, D., and N. G. Forouhi", (["Mozaffarian", "Forouhi"], False)),
        ("Smith, John, and Jane Doe", (["Smith", "Doe"], False)),
        (
            "N. M. Gamage, D. Ishtaweera, M. Weigel, and A. Withana",
            (["Gamage", "Ishtaweera", "Weigel", "Withana"], False),
        ),
        ("K. Grauman, X. Liu, et al.", (["Grauman", "Liu"], True)),
        ("Lesser LI, Ebbeling CB, Goozner M", (["Lesser", "Ebbeling", "Goozner"], False)),
        ("Chiang HC, Huang V, Cornelius LA, et al", (["Chiang", "Huang", "Cornelius"], True)),
    ],
)
def test_parses_author_lists_of_common_styles(text: str, expected: tuple[list[str], bool]) -> None:
    assert surnames(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Phys. Rev. Lett. 116",
        "Cancer and itch",
        "Smith, J. 2020",
        "A. B. Smith and C. Doe, Phys. Rev. Lett",
    ],
)
def test_rejects_text_that_is_not_only_authors(text: str) -> None:
    assert parse_authors(text) is None


def test_keeps_a_corporate_author_as_raw_text() -> None:
    [author] = parse_organisation("Centers for Disease Control and Prevention.") or []

    assert (author.raw, author.surname) == ("Centers for Disease Control and Prevention", None)


def test_rejects_a_long_sentence_as_a_corporate_author() -> None:
    assert (
        parse_organisation("This is a footnote that explains a point at length in the text") is None
    )

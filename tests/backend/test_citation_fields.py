import pytest

from backend.services import citation_fields


@pytest.mark.parametrize(
    ("text", "doi"),
    [
        (
            "Smith 2016, ApJ, 833, 252. doi:10.3847/1538-4357/833/2/252",
            "10.3847/1538-4357/833/2/252",
        ),
        ("Obes. Rev., 17(2). https://doi.org/10.1111/obr.12334.", "10.1111/obr.12334"),
        ("NCHS. https://dx.doi.org/10.15620/cdc:128423.", "10.15620/cdc:128423"),
        ("Lancet (10.1016/S0140-6736(20)30183-5).", "10.1016/S0140-6736(20)30183-5"),
    ],
)
def test_finds_a_doi_in_any_notation(text: str, doi: str) -> None:
    assert citation_fields.find_doi(text) == doi


def test_finds_no_doi_where_there_is_none() -> None:
    assert citation_fields.find_doi("Smith J., 2020, MNRAS, 464, L36") is None


@pytest.mark.parametrize(
    ("text", "arxiv_id"),
    [
        ("Harris, W. E. 2010, arXiv e-prints, arXiv:1012.3224", "1012.3224"),
        ("Doe, J. 2001, astro-ph/0101001", None),
        ("Doe, J. 2001, arXiv:astro-ph/0101001", "astro-ph/0101001"),
        ("https://doi.org/10.48550/arXiv.2301.12345v2", "2301.12345v2"),
    ],
)
def test_finds_an_arxiv_id(text: str, arxiv_id: str | None) -> None:
    assert citation_fields.find_arxiv_id(text) == arxiv_id


def test_finds_the_first_url_that_is_not_a_doi_link() -> None:
    text = "https://doi.org/10.1/x. See https://www.cdc.gov/nchs/data.htm."

    assert citation_fields.find_url(text) == "https://www.cdc.gov/nchs/data.htm"


def test_ignores_years_in_identifiers_and_access_dates() -> None:
    text = (
        "Survey (n.d.). NSCH 2018-19. Retrieved February 24, 2021, from "
        "https://example.org/2015/page. doi:10.1/2017"
    )

    assert citation_fields.find_years(text) == ["2018"]


def test_drops_the_pages_that_cite_an_entry() -> None:
    text = "Z. Hu. Gaze analysis. In VRW, pp. 543-544. IEEE, 2020. 1, 2"

    assert citation_fields.strip_back_references(text) == (
        "Z. Hu. Gaze analysis. In VRW, pp. 543-544. IEEE, 2020."
    )


def test_keeps_a_volume_number_at_the_end() -> None:
    assert citation_fields.strip_back_references("Proc. SPIE, Vol. 1") == "Proc. SPIE, Vol. 1"


def test_joins_a_url_broken_at_a_hyphen_without_losing_the_hyphen() -> None:
    lines = ["Tracker. https://www.example.org/chart-collection/quality-", "compare-countries/."]

    assert citation_fields.join_lines(lines) == (
        "Tracker. https://www.example.org/chart-collection/quality-compare-countries/."
    )


def test_repairs_a_word_hyphenated_at_a_line_break() -> None:
    assert citation_fields.join_lines(["a well-known pheno-", "menon"]) == "a well-known phenomenon"


def test_repairs_accents_stored_before_their_letter() -> None:
    assert citation_fields.repair_text("G. Lavou  ́e and A. ˇSaˇsinka") == (
        "G. Lavoué and A. Šašinka"
    )


def test_repairs_a_url_split_after_the_scheme() -> None:
    assert citation_fields.repair_text("https: //docs.nvidia.com") == "https://docs.nvidia.com"

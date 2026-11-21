import pytest

from backend.core.exceptions import ReferencesNotFoundError
from backend.schemas.reference import ReferenceType
from backend.services.reference_extractor import ReferenceExtractor


def extract(text: str) -> list[str]:
    return [reference.raw_text for reference in ReferenceExtractor().extract(text).references]


def test_parses_mnras_style_references() -> None:
    text = """References
Askar A., Szkudlarek M.,
Bulik T., 2017, MNRAS, 464, L36
Smith J., 2020, ApJ, 900, 12
Smith J., 2020, arXiv e-prints, p. arXiv:2001.00001
"""

    result = ReferenceExtractor().extract(text)

    assert [(r.index, r.type) for r in result.references] == [
        (1, ReferenceType.JOURNAL),
        (2, ReferenceType.JOURNAL),
        (3, ReferenceType.ARXIV),
    ]
    assert result.references[0].raw_text == (
        "Askar A., Szkudlarek M., Bulik T., 2017, MNRAS, 464, L36"
    )
    assert len(result.issues) == 1
    assert result.issues[0].startswith("Smith 2020: 2 entries")


def test_splits_ligatures_from_the_pdf() -> None:
    text = "References\nZĳlstra A., 2017, MNRAS, 1, 2\nDoe B., 2018, MNRAS, 3, 4\n"

    assert ReferenceExtractor().extract(text).references[0].authors[0].surname == "Zijlstra"


def test_keeps_a_bare_number_that_ends_a_wrapped_entry() -> None:
    text = """References
Belczynski K., Bulik T., 2002, The Astrophysical Journal, 572,
407
Bekki K., 2011, MNRAS, 412, 2241
"""

    assert extract(text) == [
        "Belczynski K., Bulik T., 2002, The Astrophysical Journal, 572, 407",
        "Bekki K., 2011, MNRAS, 412, 2241",
    ]


def test_leaves_other_layouts_unparsed() -> None:
    result = ReferenceExtractor().extract("References\n[1] First. 2020.\n[2] Second. 2021.")

    assert {r.type for r in result.references} == {ReferenceType.UNPARSED}
    assert all(not r.issues for r in result.references)
    assert result.issues == []


def test_splits_bracket_numbered_references() -> None:
    text = """Intro text.
References
[1] A. Smith, B. Jones. Deep learning for graphs. Nature, 2020.
[2] C. Lee. Attention revisited. Proceedings of
ICML, 2019.
"""

    assert extract(text) == [
        "A. Smith, B. Jones. Deep learning for graphs. Nature, 2020.",
        "C. Lee. Attention revisited. Proceedings of ICML, 2019.",
    ]


def test_splits_dot_numbered_references() -> None:
    text = """7. REFERENCES
1. Smith J. First paper. 2018.
2. Doe A. Second paper
with a wrapped line. 2019.
3) Roe B. Third paper. 2020.
"""

    assert extract(text) == [
        "Smith J. First paper. 2018.",
        "Doe A. Second paper with a wrapped line. 2019.",
        "Roe B. Third paper. 2020.",
    ]


def test_ignores_out_of_sequence_numbers_inside_an_entry() -> None:
    text = """References
1. Smith J. A long title that wraps
2019. More of the same entry.
2. Doe A. Second paper. 2020.
"""

    assert extract(text) == [
        "Smith J. A long title that wraps 2019. More of the same entry.",
        "Doe A. Second paper. 2020.",
    ]


def test_splits_author_year_references() -> None:
    text = """References
Smith, J., Doe, A. (2020). Deep learning for graphs. Nature, 12(3),
45-67.
Lee, C. (2019). Attention revisited. In Proceedings of ICML.
Roe, B., Poe, E. (2018). Third paper. Science.
"""

    assert extract(text) == [
        "Smith, J., Doe, A. (2020). Deep learning for graphs. Nature, 12(3), 45-67.",
        "Lee, C. (2019). Attention revisited. In Proceedings of ICML.",
        "Roe, B., Poe, E. (2018). Third paper. Science.",
    ]


def test_does_not_split_a_wrapped_author_list() -> None:
    text = """References
Smith, J., Doe, A., Lee,
C., Roe, B. (2020). Many authors. Nature.
Poe, E. (2018). Second paper. Science.
"""

    assert extract(text) == [
        "Smith, J., Doe, A., Lee, C., Roe, B. (2020). Many authors. Nature.",
        "Poe, E. (2018). Second paper. Science.",
    ]


def test_uses_the_last_heading_because_the_table_of_contents_has_one_too() -> None:
    text = """Contents
References
Introduction
Body text.
References
[1] First entry. 2020.
[2] Second entry. 2021.
"""

    assert extract(text) == ["First entry. 2020.", "Second entry. 2021."]


def test_stops_at_the_appendix() -> None:
    text = """References
[1] First entry. 2020.
[2] Second entry. 2021.
Appendix A
Extra material that is not a reference.
"""

    assert extract(text) == ["First entry. 2020.", "Second entry. 2021."]


def test_drops_page_numbers_between_entries() -> None:
    text = """References
[1] First entry. 2020.
12
[2] Second entry. 2021.
"""

    assert extract(text) == ["First entry. 2020.", "Second entry. 2021."]


def test_repairs_words_hyphenated_at_a_line_break() -> None:
    text = """References
[1] Smith J. Conv-
olutional networks. 2020.
[2] Doe A. Second entry. 2021.
"""

    assert extract(text)[0] == "Smith J. Convolutional networks. 2020."


def test_recognises_a_polish_heading() -> None:
    text = """Bibliografia
[1] Kowalski J. Pierwsza praca. 2020.
[2] Nowak A. Druga praca. 2021.
"""

    assert extract(text) == ["Kowalski J. Pierwsza praca. 2020.", "Nowak A. Druga praca. 2021."]


def test_raises_when_there_is_no_references_heading() -> None:
    with pytest.raises(ReferencesNotFoundError):
        extract("Just some text without a bibliography.")


def test_raises_when_the_references_section_is_empty() -> None:
    with pytest.raises(ReferencesNotFoundError):
        extract("References\n\n")


def test_parses_an_aas_style_list() -> None:
    text = """References
Anderson, J., Piotto, G., King, I. R., et al. 2009, ApJ, 697, L58
Scalco, M., Libralato, M., Gerasimov, R., et al. 2024b, A&A, 689, A59
van Saders, J. L. & Pinsonneault, M. H. 2012, ApJ, 751, 98
"""

    references = ReferenceExtractor().extract(text).references

    assert [(r.type, r.authors[0].surname, r.journal, r.volume, r.page) for r in references] == [
        (ReferenceType.JOURNAL, "Anderson", "ApJ", "697", "L58"),
        (ReferenceType.JOURNAL, "Scalco", "A&A", "689", "A59"),
        (ReferenceType.JOURNAL, "van Saders", "ApJ", "751", "98"),
    ]


def test_reads_a_doi_on_the_line_after_an_entry() -> None:
    text = """References
Bekki, K., Couch, W. J., Beasley, M. A., et al. 2004, ApJ, 610, L93.
doi:10.1086/423372
Bellini, A., Anderson, J., & Bedin, L. R. 2011, PASP, 123, 622.
doi:10.1086/659878
"""

    assert [r.doi for r in ReferenceExtractor().extract(text).references] == [
        "10.1086/423372",
        "10.1086/659878",
    ]


def test_reads_a_doi_at_the_end_of_an_mnras_entry() -> None:
    text = (
        "References\nSmith J., 2020, MNRAS, 464, L36\nDoe A., 2021, ApJ, 900, 12, doi:10.3847/abc\n"
    )

    assert [r.doi for r in ReferenceExtractor().extract(text).references] == [None, "10.3847/abc"]


def test_splits_an_unnumbered_list_with_initials_first() -> None:
    text = """References
H. Gao and E. Kasneci. Eye-tracking-based prediction of user experience. In Computer
Graphics Forum, vol. 41, pp. 589-599. Wiley, 2022. 1
K. Grauman, A. Westbury, E. Byrne, Z. Chavis, A. Furnari, R. Girdhar, J. Hamburger,
H. Jiang, M. Liu, X. Liu, et al. Ego4d: Around the world. In CVPR, pp. 18995-19012, 2022. 2
"""

    references = ReferenceExtractor().extract(text).references

    assert [(r.authors[0].surname, r.year) for r in references] == [
        ("Gao", "2022"),
        ("Grauman", "2022"),
    ]


def test_uses_a_notes_heading_only_without_a_references_heading() -> None:
    notes = (
        "Notes\n1. Daly, M. (2022). Depression. JAMA, 70, 4.\n2. Fang, M. (2024). X. JAMA, 3, 1.\n"
    )
    both = "References\n[1] First. 2020.\n[2] Second. 2021.\nNotes\n1. A comment.\n"

    assert len(extract(notes)) == 2
    assert extract(both) == ["First. 2020.", "Second. 2021. Notes 1. A comment."]

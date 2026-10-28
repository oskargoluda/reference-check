import pytest

from backend.core.exceptions import ReferencesNotFoundError
from backend.services.reference_extractor import ReferenceExtractor


def extract(text: str) -> list[str]:
    return ReferenceExtractor().extract(text)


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

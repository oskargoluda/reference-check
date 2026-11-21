from backend.schemas.document import DocumentPage, ParsedDocument, TextLine
from backend.services.footnote_extractor import FootnoteExtractor

BODY = 10.0
NOTE = 7.0


def body(text: str, y: float) -> TextLine:
    return TextLine(text=text, font_size=BODY, y=y)


def note(text: str, y: float) -> TextLine:
    return TextLine(text=text, font_size=NOTE, y=y)


def page(*lines: TextLine) -> DocumentPage:
    return DocumentPage(lines=[body("Body text " * 20, 700), *lines])


def extract(*pages: DocumentPage) -> list[str]:
    result = FootnoteExtractor().extract(ParsedDocument(text="", pages=list(pages)))
    return [reference.raw_text for reference in result.references]


def test_reads_footnotes_numbered_across_pages() -> None:
    first = page(
        note("1 Wisk, L. E., & Sharma, N. (2025). Prevalence and Trends. Academic", 120),
        note("Pediatrics, 25(4), 102810.", 110),
        note("2 Daly, M. (2022). Depression. Journal of Adolescent Health, 70(3), 445-452.", 100),
    )
    second = page(note("3 Fang, M. (2024). Diabetes. JAMA, 331(16), 1411-1413.", 100))

    assert extract(first, second) == [
        "Wisk, L. E., & Sharma, N. (2025). Prevalence and Trends. Academic Pediatrics, 25(4), "
        "102810.",
        "Daly, M. (2022). Depression. Journal of Adolescent Health, 70(3), 445-452.",
        "Fang, M. (2024). Diabetes. JAMA, 331(16), 1411-1413.",
    ]


def test_leaves_out_captions_and_page_numbers() -> None:
    footnotes = page(
        TextLine(text="Prevalence of Obesity (1990-2022)", font_size=14, y=550),
        note("1 Daly, M. (2022). Depression. JAMA, 70(3), 445-452.", 120),
        TextLine(text="12", font_size=11, y=50),
    )

    assert extract(footnotes) == ["Daly, M. (2022). Depression. JAMA, 70(3), 445-452."]


def test_orders_lines_top_to_bottom_whatever_the_extraction_order() -> None:
    footnotes = page(
        note("Health, 70(3), 445-452.", 110),
        note("1 Daly, M. (2022). Depression. Journal of Adolescent", 120),
    )

    assert extract(footnotes) == [
        "Daly, M. (2022). Depression. Journal of Adolescent Health, 70(3), 445-452."
    ]


def test_skips_ibid_comments_and_repeats() -> None:
    footnotes = page(
        note("1 Daly, M. (2022). Depression. JAMA, 70(3), 445-452.", 140),
        note("2 Ibid., 447.", 130),
        note("3 We use the term loosely here.", 120),
        note("4 Daly, M. (2022). Depression. JAMA, 70(3), 445-452.", 110),
    )

    result = FootnoteExtractor().extract(ParsedDocument(text="", pages=[footnotes]))

    assert len(result.references) == 1
    assert result.skipped == 3


def test_a_number_inside_a_footnote_does_not_start_a_new_one() -> None:
    footnotes = page(
        note("1 Novelly, T. (2022). Study shows that", 120),
        note("1 in 5 children are obese. Military.com. https://www.military.com/a.html", 110),
    )

    assert extract(footnotes) == [
        "Novelly, T. (2022). Study shows that 1 in 5 children are obese. Military.com. "
        "https://www.military.com/a.html"
    ]


def test_follows_numbering_that_restarts_on_a_new_page() -> None:
    first = page(note("1 Daly, M. (2022). Depression. JAMA, 70(3), 445-452.", 100))
    second = page(note("1 Fang, M. (2024). Diabetes. JAMA, 331(16), 1411-1413.", 100))

    assert len(extract(first, second)) == 2


def test_finds_nothing_when_no_text_is_smaller_than_the_body() -> None:
    assert extract(page(body("1 Daly, M. (2022). Depression. JAMA, 70(3), 445-452.", 100))) == []


def test_ignores_small_text_with_no_body_text_above_it() -> None:
    lonely = DocumentPage(lines=[note("1 Daly, M. (2022). Depression. JAMA, 70(3), 445.", 100)])

    assert extract(page(), lonely) == []

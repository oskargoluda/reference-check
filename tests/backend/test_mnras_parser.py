from backend.schemas.reference import ReferenceType
from backend.services.mnras_parser import cross_checks, parse_entry, split_entries


def test_parses_a_journal_entry_with_a_letters_page() -> None:
    reference = parse_entry("Askar A., Szkudlarek M., Bulik T., 2017, MNRAS, 464, L36")

    assert reference.type == ReferenceType.JOURNAL
    assert [a.surname for a in reference.authors] == ["Askar", "Szkudlarek", "Bulik"]
    assert (reference.year, reference.journal, reference.volume, reference.page) == (
        "2017",
        "MNRAS",
        "464",
        "L36",
    )
    assert reference.page_kind == "page in the Letters section"
    assert reference.issues == []


def test_parses_surnames_with_prefixes_and_hyphenated_initials() -> None:
    reference = parse_entry("van der Marel R. P., Lee J.-W., 2019, ApJ, 872, 24")

    assert [(a.surname, a.initials) for a in reference.authors] == [
        ("van der Marel", "R. P."),
        ("Lee", "J.-W."),
    ]


def test_replaces_a_full_journal_name_with_its_abbreviation() -> None:
    reference = parse_entry("Smith J., 2020, The Astrophysical Journal, 900, 12")

    assert reference.journal == "ApJ"
    assert reference.issues == ["full journal name instead of abbreviation -> ApJ"]


def test_does_not_fail_on_a_page_range_in_apjs() -> None:
    reference = parse_entry("Smith J., 2020, ApJS, 250, 12-15")

    assert reference.type == ReferenceType.JOURNAL
    assert reference.page == "12-15"
    assert reference.page_kind is None


def test_marks_a_short_apjs_page_as_an_article_number() -> None:
    assert parse_entry("Smith J., 2020, ApJS, 250, 12").page_kind == "probably an article number"


def test_parses_an_arxiv_preprint() -> None:
    reference = parse_entry("Doe A., 2021, arXiv e-prints, p. arXiv:2101.01234")

    assert reference.type == ReferenceType.ARXIV
    assert reference.arxiv_id == "2101.01234"
    assert reference.issues == ["preprint - check whether a published version exists"]


def test_flags_an_arxiv_entry_without_an_identifier() -> None:
    reference = parse_entry("Doe A., 2021, arXiv e-prints")

    assert reference.type == ReferenceType.ARXIV
    assert reference.arxiv_id is None
    assert "WITHOUT an identifier" in reference.issues[0]


def test_parses_an_in_press_entry() -> None:
    reference = parse_entry("Doe A., 2022, A&A")

    assert reference.type == ReferenceType.IN_PRESS
    assert reference.journal == "A&A"


def test_parses_a_proceedings_entry() -> None:
    reference = parse_entry(
        "Doe J., 2010, in Smith A., Lee B., eds, Star Clusters Vol. 423 of ASP Conf. Ser.,"
        " Dynamics of clusters. pp 10-20"
    )

    assert reference.type == ReferenceType.PROCEEDINGS
    assert (reference.editors, reference.book, reference.volume) == (
        "Smith A., Lee B.",
        "Star Clusters",
        "423",
    )
    assert (reference.series, reference.chapter, reference.pages) == (
        "ASP Conf. Ser.",
        "Dynamics of clusters",
        "10-20",
    )


def test_parses_a_book_entry() -> None:
    reference = parse_entry("Binney J., Tremaine S., 2008, Galactic Dynamics. p. 885")

    assert reference.type == ReferenceType.BOOK
    assert (reference.title, reference.pages) == ("Galactic Dynamics", "885")


def test_reads_et_al_as_a_truncated_author_list_not_an_author() -> None:
    reference = parse_entry("Bellini A., et al., 2015, ApJ, 810, L13")

    assert [a.surname for a in reference.authors] == ["Bellini"]
    assert reference.et_al is True
    assert reference.issues == []


def test_parses_a_book_with_a_publisher_and_address() -> None:
    reference = parse_entry(
        "Binney J., Tremaine S., 2008, Galactic Dynamics: Second Edition."
        " Princeton University Press, Princeton, NJ USA"
    )

    assert reference.type == ReferenceType.BOOK
    assert reference.title == "Galactic Dynamics: Second Edition"
    assert reference.publisher == "Princeton University Press, Princeton, NJ USA"
    assert reference.doi is None
    assert reference.issues == []


def test_parses_a_book_with_a_publisher_and_doi() -> None:
    reference = parse_entry(
        "Heggie D., Hut P., 2003, The Gravitational Million–Body Problem. Cambridge University"
        " Press, doi:10.1017/CBO9781139164535"
    )

    assert reference.type == ReferenceType.BOOK
    assert reference.title == "The Gravitational Million–Body Problem"
    assert reference.publisher == "Cambridge University Press"
    assert reference.doi == "10.1017/CBO9781139164535"


def test_does_not_treat_an_abbreviated_in_press_journal_as_a_book() -> None:
    reference = parse_entry("Doe A., 2022, Phys. Rev. Lett.")

    assert reference.type == ReferenceType.IN_PRESS


def test_flags_a_truncated_author_list() -> None:
    reference = parse_entry("Smith J. e. a., 2020, MNRAS, 1, 2")

    assert reference.issues == ["truncated author list ('e. a.' = et al.) after Smith"]


def test_returns_unparsed_when_there_is_no_year() -> None:
    reference = parse_entry("Smith J., MNRAS, 464, L36")

    assert reference.type == ReferenceType.UNPARSED
    assert reference.issues == ["no year found (expected ', YYYY,')"]


def test_returns_unparsed_when_the_part_after_the_year_is_unknown() -> None:
    reference = parse_entry("Smith J., 2020, MNRAS, 464, L36, extra")

    assert reference.type == ReferenceType.UNPARSED
    assert reference.issues[0].startswith("unrecognised part after the year")


def test_splits_wrapped_entries_and_drops_page_footers() -> None:
    raw = """Askar A., Szkudlarek M.,
Bulik T., 2017, MNRAS, 464, L36
MNRAS 000, 1–20 (2022)
Baumgardt H., 2017, MNRAS,
464, 2174
"""

    assert split_entries(raw) == [
        "Askar A., Szkudlarek M., Bulik T., 2017, MNRAS, 464, L36",
        "Baumgardt H., 2017, MNRAS, 464, 2174",
    ]


def test_repairs_words_and_names_hyphenated_at_a_line_break() -> None:
    raw = """Heggie D., Hut P., 2003, The Gravitational Million–Body Prob-
lem. Cambridge University Press
Bulik T., Gondek-
Rosińska D., 2018, MNRAS, 1, 2
"""

    assert split_entries(raw) == [
        "Heggie D., Hut P., 2003, The Gravitational Million–Body Problem."
        " Cambridge University Press",
        "Bulik T., Gondek-Rosińska D., 2018, MNRAS, 1, 2",
    ]


def test_restores_spaces_lost_in_justified_lines() -> None:
    raw = """Askar A., Szkudlarek M., 2017,
MNRAS, 464, L36
BastianN.,LamersH. J.G.L.M.,deMinkS.E., LongmoreS.N.,Goodwin
S. P., Gieles M., 2013, MNRAS, 436, 2398
BelloniD.,AskarA.,GierszM.,KroupaP.,Rocha-PintoH.J.,2017,MNRAS,
471, 2812
"""

    assert split_entries(raw) == [
        "Askar A., Szkudlarek M., 2017, MNRAS, 464, L36",
        "Bastian N., Lamers H. J. G. L. M., de Mink S. E., Longmore S. N., Goodwin S. P., "
        "Gieles M., 2013, MNRAS, 436, 2398",
        "Belloni D., Askar A., Giersz M., Kroupa P., Rocha-Pinto H. J., 2017, MNRAS, 471, 2812",
    ]


def test_restores_a_glued_van_der_prefix_at_the_end_of_a_line() -> None:
    raw = """Bellini A., Anderson J., vander
Marel R. P., 2015, ApJ, 810, L13
"""

    reference = parse_entry(split_entries(raw)[0])

    assert [a.surname for a in reference.authors] == ["Bellini", "Anderson", "van der Marel"]


def test_drops_the_page_footer_and_the_running_header_of_the_next_page() -> None:
    raw = """Li C., Wang Y., 2020, ApJ, 893, 17
MNRAS000, 1–20 (2022)
MOCCA – Multiple stellar populations 17
Lucatello S., Sollima A., 2015, A&A, 584, A52
"""

    assert split_entries(raw) == [
        "Li C., Wang Y., 2020, ApJ, 893, 17",
        "Lucatello S., Sollima A., 2015, A&A, 584, A52",
    ]


def test_keeps_a_continuation_line_that_follows_the_footer() -> None:
    raw = """Fregeau J. M., Cheung P., 2004, MNRAS,
MNRAS 000, 1–20 (2022)
352, 1
"""

    assert split_entries(raw) == ["Fregeau J. M., Cheung P., 2004, MNRAS, 352, 1"]


def test_parses_proceedings_with_glued_volume_and_series() -> None:
    reference = parse_entry(
        "Maschberger T., Clarke C., 2012, in Capuzzo-Dolcetta R., Limongi M., eds, Advances,"
        " andOutcomeVol.453ofAstronomicalSocietySeries, Global Mass Segregation. p. 367"
    )

    assert reference.type == ReferenceType.PROCEEDINGS
    assert (reference.volume, reference.series, reference.pages) == (
        "453",
        "AstronomicalSocietySeries",
        "367",
    )


def test_reports_ambiguous_author_year_pairs() -> None:
    parsed = [
        parse_entry("Smith J., 2020, MNRAS, 1, 2"),
        parse_entry("Smith J., 2020, ApJ, 3, 4"),
        parse_entry("Smith J., 2021a, ApJ, 5, 6"),
    ]

    assert cross_checks(parsed) == [
        "Smith 2020: 2 entries without 'a/b' suffixes "
        "(the in-text citation 'Smith et al. 2020' is ambiguous)"
    ]


def test_reports_inconsistent_surname_spelling() -> None:
    parsed = [
        parse_entry("Gondek-Rosińska D., 2018, MNRAS, 1, 2"),
        parse_entry("Gondek-Rosinska D., 2019, MNRAS, 3, 4"),
    ]

    assert cross_checks(parsed) == [
        "inconsistent surname spelling: ['Gondek-Rosinska', 'Gondek-Rosińska']"
    ]


def test_reports_nothing_for_a_clean_list() -> None:
    parsed = [
        parse_entry("Smith J., 2020, MNRAS, 1, 2"),
        parse_entry("Doe A., 2021, ApJ, 3, 4"),
    ]

    assert cross_checks(parsed) == []

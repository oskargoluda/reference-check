import pytest

from backend.schemas.reference import ReferenceType
from backend.services.style_parsers import parse_entry

STYLES = [
    pytest.param(
        "Anderson, J., Piotto, G., King, I. R., et al. 2009, ApJ, 697, L58",
        (ReferenceType.JOURNAL, "Anderson", "2009", "ApJ", "697", None, "L58"),
        id="AAS",
    ),
    pytest.param(
        "Scalco, M., Bedin, L., & Vesperini, E. 2024a, A&A, 688, A180",
        (ReferenceType.JOURNAL, "Scalco", "2024a", "A&A", "688", None, "A180"),
        id="A&A with year suffix",
    ),
    pytest.param(
        "Wisk, L. E., & Sharma, N. (2025). Prevalence and Trends in Pediatric-Onset Chronic "
        "Conditions in the United States, 1999-2018. Academic Pediatrics, 25(4), 102810.",
        (ReferenceType.JOURNAL, "Wisk", "2025", "Academic Pediatrics", "25", "4", "102810"),
        id="APA",
    ),
    pytest.param(
        "LeCun, Y., Bengio, Y. and Hinton, G., 2015. Deep learning. Nature, 521(7553), pp.436-444.",
        (ReferenceType.JOURNAL, "LeCun", "2015", "Nature", "521", "7553", "436-444"),
        id="Harvard",
    ),
    pytest.param(
        "Mozaffarian, D., and N. G. Forouhi. 2018. Dietary guidelines and health. BMJ 360:k822.",
        (ReferenceType.JOURNAL, "Mozaffarian", "2018", "BMJ", "360", None, "k822"),
        id="Chicago author-date",
    ),
    pytest.param(
        'Smith, John, and Jane Doe. "The Title of the Article." Journal of Things 12, no. 3 '
        "(2019): 45-67.",
        (ReferenceType.JOURNAL, "Smith", "2019", "Journal of Things", "12", "3", "45-67"),
        id="Chicago notes-bibliography",
    ),
    pytest.param(
        'Doe, Jane. "Another Title." Modern Philology, vol. 115, no. 2, 2017, pp. 238-58.',
        (ReferenceType.JOURNAL, "Doe", "2017", "Modern Philology", "115", "2", "238-58"),
        id="MLA",
    ),
    pytest.param(
        'J. K. Author, "Title of article," IEEE Trans. Antennas Propag., vol. 64, no. 3, '
        "pp. 1213-1218, Mar. 2016.",
        (
            ReferenceType.JOURNAL,
            "Author",
            "2016",
            "IEEE Trans. Antennas Propag",
            "64",
            "3",
            "1213-1218",
        ),
        id="IEEE",
    ),
    pytest.param(
        "Chiang HC, Huang V, Cornelius LA. Cancer and itch. Semin Cutan Med Surg. "
        "2011;30(2):107-112.",
        (ReferenceType.JOURNAL, "Chiang", "2011", "Semin Cutan Med Surg", "30", "2", "107-112"),
        id="Vancouver",
    ),
    pytest.param(
        "Lesser LI, Ebbeling CB, Goozner M (2007) Relationship between funding source and "
        "conclusion. PLoS Med 4(1): e5.",
        (ReferenceType.JOURNAL, "Lesser", "2007", "PLoS Med", "4", "1", "e5"),
        id="PLOS",
    ),
    pytest.param(
        "K. S. Novoselov, A. K. Geim, and S. V. Morozov, Science 306, 666 (2004).",
        (ReferenceType.JOURNAL, "Novoselov", "2004", "Science", "306", None, "666"),
        id="APS",
    ),
    pytest.param(
        "Z. Hu, A. Bulling, S. Li, and G. Wang. Fixationnet: Forecasting eye fixations. IEEE "
        "Transactions on Visualization and Computer Graphics, 27(5):2681-2690, 2021. 1, 2",
        (
            ReferenceType.JOURNAL,
            "Hu",
            "2021",
            "IEEE Transactions on Visualization and Computer Graphics",
            "27",
            "5",
            "2681-2690",
        ),
        id="CVPR journal",
    ),
    pytest.param(
        "H. Gao and E. Kasneci. Eye-tracking-based prediction. In Computer Graphics Forum, "
        "vol. 41, pp. 589-599. Wiley Online Library, 2022. 1",
        (
            ReferenceType.PROCEEDINGS,
            "Gao",
            "2022",
            "Computer Graphics Forum",
            "41",
            None,
            "589-599",
        ),
        id="CVPR proceedings",
    ),
    pytest.param(
        "Aversa, Z., Atkinson, E. J., & LeBrasseur, N. K. (2021, January). Association of infant "
        "antibiotic exposure. In Mayo Clinic Proceedings (Vol. 96, No. 1, pp. 66-77). Elsevier.",
        (
            ReferenceType.PROCEEDINGS,
            "Aversa",
            "2021",
            "Mayo Clinic Proceedings",
            "96",
            "1",
            "66-77",
        ),
        id="APA proceedings",
    ),
]


@pytest.mark.parametrize(("entry", "expected"), STYLES)
def test_parses_the_common_citation_styles(entry: str, expected: tuple[object, ...]) -> None:
    reference = parse_entry(entry)

    venue = reference.journal or reference.book
    pages = reference.page or reference.pages
    first_author = reference.authors[0].surname if reference.authors else None
    assert (
        reference.type,
        first_author,
        reference.year,
        venue,
        reference.volume,
        reference.issue,
        pages,
    ) == expected


def test_reads_the_title_after_an_apa_year() -> None:
    reference = parse_entry(
        "Cizza, G., & Rother, K. I. (2012). Rising incidence of childhood diabetes. A mini review. "
        "Journal of endocrinological investigation, 35, 541-546."
    )

    assert reference.title == "Rising incidence of childhood diabetes. A mini review"
    assert reference.journal == "Journal of endocrinological investigation"


def test_reads_a_quoted_title() -> None:
    reference = parse_entry(
        'A. Vaswani and N. Shazeer, "Attention is all you need," in Proc. NIPS, 2017.'
    )

    assert reference.title == "Attention is all you need"


def test_reads_the_doi_after_an_aas_entry() -> None:
    reference = parse_entry(
        "Bekki, K., Couch, W. J., Beasley, M. A., et al. 2004, ApJ, 610, L93. doi:10.1086/423372"
    )

    assert (reference.type, reference.doi, reference.page) == (
        ReferenceType.JOURNAL,
        "10.1086/423372",
        "L93",
    )


def test_reads_an_arxiv_preprint_in_aas_style() -> None:
    reference = parse_entry("Harris, W. E. 2010, arXiv e-prints, arXiv:1012.3224")

    assert (reference.type, reference.arxiv_id, reference.journal, reference.title) == (
        ReferenceType.ARXIV,
        "1012.3224",
        "arXiv e-prints",
        None,
    )


def test_reads_a_web_report_by_an_organisation() -> None:
    reference = parse_entry(
        "Centers for Disease Control and Prevention. (2023, November 29). National diabetes "
        "statistics report. https://stacks.cdc.gov/view/cdc/148231."
    )

    assert (reference.type, reference.authors[0].raw, reference.year, reference.url) == (
        ReferenceType.WEB,
        "Centers for Disease Control and Prevention",
        "2023",
        "https://stacks.cdc.gov/view/cdc/148231",
    )
    assert reference.title == "National diabetes statistics report"


def test_takes_an_article_number_for_the_page() -> None:
    reference = parse_entry("Wisk, L. E. (2025). Prevalence. Academic Pediatrics, 102810.")

    assert (reference.volume, reference.page) == (None, "102810")


def test_does_not_take_a_publisher_and_a_year_for_a_journal() -> None:
    reference = parse_entry(
        "J. Lazar and H. Hochheiser. Research methods in HCI. Morgan Kaufmann, 2017. 2"
    )

    assert (reference.type, reference.journal, reference.title, reference.year) == (
        ReferenceType.UNPARSED,
        None,
        "Research methods in HCI",
        "2017",
    )


def test_keeps_the_year_empty_for_an_undated_work() -> None:
    reference = parse_entry(
        "NSCH. (n.d.). NSCH 2018-19: Number of conditions. https://example.org."
    )

    assert reference.year is None


def test_leaves_text_without_authors_unparsed_but_keeps_its_year() -> None:
    reference = parse_entry("National Cancer Institute, SEER-8 Registries, 1975-2022.")

    assert (reference.type, reference.authors, reference.year) == (
        ReferenceType.UNPARSED,
        [],
        "1975",
    )

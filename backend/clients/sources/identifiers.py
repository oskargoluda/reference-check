"""Identifier helpers shared by the reference sources."""

import re

# Four groups of four digits; the last character of the last group can be the check letter X.
_ORCID_ID_RE = re.compile(r"\d{4}-\d{4}-\d{4}-\d{3}[\dX]")


def bare_orcid_id(value: str | None) -> str | None:
    """The iD without its URL: "https://orcid.org/0000-0002-1825-0097" gives "0000-0002-1825-0097".

    Returns None when the value holds no ORCID iD, so a malformed one never reaches a link.
    """
    if not value:
        return None
    match = _ORCID_ID_RE.search(value.upper())
    return match.group() if match else None


def bare_orcid_ids(values: list[str | None]) -> list[str]:
    """The valid iDs, without duplicates, in their original order."""
    return list(dict.fromkeys(i for i in map(bare_orcid_id, values) if i))

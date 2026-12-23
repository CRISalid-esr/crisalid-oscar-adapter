"""SC-3, INV-5: nothing in `src/coa/` imports `coa_paris1` or names a Paris 1 value."""

import re
from pathlib import Path

import pytest
from coa_paris1.mapping import (
    CURRENCIES,
    DEFAULT_ROOT_ACTIVITY_TYPES,
    ORGANISATION_ROLES,
    PERSON_ROLES,
    STATUSES,
)

COA_SRC = Path(__file__).resolve().parents[3] / "src" / "coa"

SUBSTRINGS = ["paris1", "paris 1", "panthéon"]
"""Institution names, matched anywhere (`coa_paris1`, `COA_PARIS1_`, `Paris 1`)."""

EXCLUDED_LABELS = ["Brouillon", "Montage", "Justifié", "Identifié", "Transféré", "Conflit"]
"""The six excluded statuses (E03-REQ-03), written out by hand."""

WORDS = sorted(
    {
        *DEFAULT_ROOT_ACTIVITY_TYPES,
        *(status.label for status in STATUSES.values()),
        *CURRENCIES,
        *PERSON_ROLES,
        *ORGANISATION_ROLES,
        *EXCLUDED_LABELS,
    }
)


def _sources() -> list[Path]:
    return sorted(
        path for path in COA_SRC.rglob("*") if path.is_file() and "__pycache__" not in path.parts
    )


def test_coa_sources_are_found() -> None:
    assert COA_SRC.is_dir()
    assert COA_SRC / "plugins" / "__init__.py" in _sources()


def _hits(pattern: re.Pattern[str]) -> list[str]:
    return [
        f"{path.relative_to(COA_SRC)}:{number}"
        for path in _sources()
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if pattern.search(line)
    ]


@pytest.mark.parametrize("name", SUBSTRINGS)
def test_no_institution_name_in_coa(name: str) -> None:
    assert _hits(re.compile(re.escape(name), re.IGNORECASE)) == []


@pytest.mark.parametrize("word", WORDS)
def test_no_paris1_label_in_coa(word: str) -> None:
    assert _hits(re.compile(rf"(?<!\w){re.escape(word)}(?!\w)", re.IGNORECASE)) == []

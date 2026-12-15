"""`Paris1Plugin.transform` on synthetic Paris 1 rows (E03-REQ-02 to -11, -20 to -22).

Rows are synthetic (INV-4). The expected status table is written out here from the Paris 1
mapping companion, independently of `coa_paris1.mapping`.
"""

from collections.abc import Iterator
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from coa_paris1 import Paris1Plugin, Paris1Settings, RootActivityTypeError
from coa_paris1.mapping import split_discipline
from pydantic import ValidationError
from structlog.testing import capture_logs

from coa.oscar import oscar_session
from coa.plugins import TargetSnapshot
from coa.target.records import Identifier, Subject
from coa.target.vocab import FundingIdentifierType, SubjectScheme
from tests.conftest import OscarDatabase

ROWS_SQL = Path(__file__).with_name("paris1_rows.sql")
ROOT = "Subventions"

# code: (Oscar label, project status, funding status, funding dates kept)
MAPPED = {
    101: ("Actif", "ongoing", "ongoing", True),
    103: ("Déposé", "in_preparation", "requested", False),
    106: ("Accepté", "awaiting_start", "granted", True),
    108: ("En cours de conventionnement", "awaiting_start", "granted", False),
    109: ("Accepté en phase 2", "in_preparation", "requested", True),
    110: ("En cours de clôture", "ongoing", "ongoing", True),
    200: ("Terminé", "completed", "completed", True),
    201: ("Résilié", "aborted", "terminated", True),
    210: ("Refusé", "aborted", "not_granted", False),
    211: ("Refusé en phase 2", "aborted", "not_granted", False),
    230: ("Réorienté", "aborted", "not_granted", False),
    250: ("Abandonné", "aborted", "not_granted", False),
    275: ("Clôturé", "completed", "completed", True),
    400: ("Litige", "ongoing", "ongoing", False),
}
EXCLUDED = [102, 104, 105, 107, 220, 404]


@pytest.fixture
def oscar(oscar_db: OscarDatabase) -> Iterator[OscarDatabase]:
    oscar_db.execute(ROWS_SQL.read_text(encoding="utf-8"))
    yield oscar_db


def _transform(oscar: OscarDatabase, root: str = ROOT) -> tuple[TargetSnapshot, list[Any]]:
    with capture_logs() as logs, oscar_session(oscar.settings()) as session:
        snapshot = Paris1Plugin(root).transform(session)
    return snapshot, logs


def _by_key[R: Any](records: tuple[R, ...]) -> dict[str, R]:
    return {r.source_key: r for r in records}


def _events(logs: list[Any], event: str) -> list[dict[str, Any]]:
    return [{k: v for k, v in e.items() if k != "event"} for e in logs if e["event"] == event]


# E03-REQ-02..04, AD-29: scope
def test_scope_takes_root_subtree_mapped_statuses_with_a_project(oscar: OscarDatabase) -> None:
    snapshot, logs = _transform(oscar)
    assert [f.source_key for f in snapshot.fundings] == [f"oscar:activity:{i}" for i in range(1, 7)]
    assert [p.source_key for p in snapshot.projects] == [
        "oscar:project:1",
        "oscar:project:2",
        "oscar:project:3",
    ]
    assert snapshot.persons == () and snapshot.organisations == ()
    assert snapshot.participations == () and snapshot.organisation_roles == ()
    # Status 0 twice in the subtree (not activity 12, of another type) and one null status;
    # nothing for the excluded 102, nothing for the other type, no project or no type.
    assert _events(logs, "activities out of scope") == [
        {"status": 0, "count": 2, "log_level": "info"},
        {"status": "null", "count": 1, "log_level": "info"},
    ]


@pytest.mark.parametrize("code", [*MAPPED, *EXCLUDED])
def test_each_status(oscar: OscarDatabase, code: int) -> None:
    oscar.execute(
        "INSERT INTO activity (id, status, label, datestart, dateend, project_id, "
        f"activitytype_id) VALUES (100, {code}, 'Delta', '2026-01-01', '2026-12-31', 4, 2)"
    )
    snapshot, logs = _transform(oscar)
    fundings = _by_key(snapshot.fundings)
    projects = _by_key(snapshot.projects)
    assert [e["status"] for e in _events(logs, "activities out of scope")] == [0, "null"]
    if code not in MAPPED:
        assert "oscar:activity:100" not in fundings
        assert "oscar:project:4" not in projects
        return
    label, project_status, funding_status, dates_kept = MAPPED[code]
    funding = fundings["oscar:activity:100"]
    assert (funding.status, funding.source_status_label) == (funding_status, label)
    assert funding.project_key == "oscar:project:4"
    dates = (date(2026, 1, 1), date(2026, 12, 31)) if dates_kept else (None, None)
    assert (funding.start_date, funding.end_date) == dates
    project = projects["oscar:project:4"]
    assert (project.status, project.source_status_label) == (project_status, label)


@pytest.mark.parametrize("duplicate", [False, True])
def test_root_type_must_be_unique(oscar: OscarDatabase, duplicate: bool) -> None:
    if duplicate:
        oscar.execute(
            "INSERT INTO activitytype (id, status, label, lft, rgt) "
            "VALUES (4, 1, 'Subventions', 7, 8)"
        )
        expected = 2
    else:
        oscar.execute("UPDATE activitytype SET label = 'Subventions (ancien)' WHERE id = 1")
        expected = 0
    with pytest.raises(RootActivityTypeError, match="'Subventions'") as caught:
        _transform(oscar)
    assert caught.value.matches == expected


def test_a_child_type_as_root_narrows_the_scope(oscar: OscarDatabase) -> None:
    snapshot, _ = _transform(oscar, root="ANR")
    assert [f.source_key for f in snapshot.fundings] == ["oscar:activity:1", "oscar:activity:4"]


# E03-REQ-05..07: project
def test_project_status_dates_and_names(oscar: OscarDatabase) -> None:
    snapshot, _ = _transform(oscar)
    projects = _by_key(snapshot.projects)
    alpha = projects["oscar:project:1"]
    assert alpha.kind == "project"
    assert (alpha.name, alpha.code, alpha.acronym) == ("Projet Alpha", "ALPHA", None)
    assert alpha.description == "Projet synthétique."
    assert (alpha.status, alpha.source_status_label) == ("ongoing", "Actif")
    assert (alpha.start_date, alpha.end_date) == (date(2020, 1, 1), date(2025, 5, 31))
    assert alpha.parent_key is None

    beta = projects["oscar:project:2"]
    assert beta.acronym == "BET"
    assert (beta.status, beta.source_status_label) == ("awaiting_start", "Accepté")

    gamma = projects["oscar:project:3"]
    assert (gamma.start_date, gamma.end_date) == (None, None)
    assert gamma.subjects == ()


def test_project_status_label_is_the_lowest_code_giving_the_status(oscar: OscarDatabase) -> None:
    oscar.execute(
        "INSERT INTO activity (id, status, project_id, activitytype_id) VALUES "
        "(100, 400, 4, 1), (101, 110, 4, 2), (102, 210, 4, 1)"
    )
    snapshot, _ = _transform(oscar)
    delta = _by_key(snapshot.projects)["oscar:project:4"]
    assert (delta.status, delta.source_status_label) == ("ongoing", "En cours de clôture")


# E03-REQ-20, AD-36: subjects
def test_subjects_one_erc_subject_per_distinct_discipline(oscar: OscarDatabase) -> None:
    snapshot, _ = _transform(oscar)
    alpha = _by_key(snapshot.projects)["oscar:project:1"]
    assert alpha.subjects == (
        Subject(scheme=SubjectScheme.ERC, code=None, label="Libre"),
        Subject(scheme=SubjectScheme.ERC, code="SH1_10", label="Marchés et organisations"),
        Subject(scheme=SubjectScheme.ERC, code="SH2", label="SH2"),
    )


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("SH1_10 - Marchés et organisations", ("SH1_10", "Marchés et organisations")),
        ("SH1_10-Marchés", ("SH1_10", "Marchés")),
        ("PE1 - Mathématiques", ("PE1", "Mathématiques")),
        ("LS2_3 - Génétique - génomique", ("LS2_3", "Génétique - génomique")),
        ("SH2", ("SH2", "SH2")),
        ("SH2 - ", ("SH2", "SH2 - ")),
        ("Libre", (None, "Libre")),
        ("sh1 - minuscule", (None, "sh1 - minuscule")),
        ("SH1 Marchés", (None, "SH1 Marchés")),
    ],
)
def test_split_discipline(label: str, expected: tuple[str | None, str]) -> None:
    assert split_discipline(label) == expected


# E03-REQ-08..11, AD-37: fundings
def test_fundings(oscar: OscarDatabase) -> None:
    snapshot, _ = _transform(oscar)
    fundings = _by_key(snapshot.fundings)

    alpha2 = fundings["oscar:activity:2"]
    assert (alpha2.name, alpha2.project_key) == ("Alpha phase 2", "oscar:project:1")
    assert (alpha2.amount, alpha2.currency) == (Decimal("1234.56"), "EUR")
    assert alpha2.identifiers == (
        Identifier(type=FundingIdentifierType.LOCAL, value="2021DRI00002"),
    )

    deposit = fundings["oscar:activity:3"]
    assert (deposit.status, deposit.source_status_label) == ("requested", "Déposé")
    assert (deposit.start_date, deposit.end_date) == (None, None)
    assert (deposit.amount, deposit.currency) == (Decimal("5000.00"), "EUR")
    assert deposit.identifiers == ()

    granted = fundings["oscar:activity:4"]
    assert (granted.status, granted.source_status_label) == ("granted", "Accepté")
    assert (granted.start_date, granted.end_date) == (date(2026, 2, 1), date(2029, 1, 31))
    assert (granted.amount, granted.currency) == (Decimal("10000.00"), "USD")
    assert [i.value for i in granted.identifiers] == ["2026DRI00004"]


# AD-33: currency
def test_unmapped_or_missing_currency_nulls_the_amount(oscar: OscarDatabase) -> None:
    oscar.execute(
        "INSERT INTO activity (id, status, amount, project_id, activitytype_id, currency_id) "
        "VALUES (100, 101, 50, 3, 1, 3), (101, 101, NULL, 3, 1, 1)"
    )
    snapshot, logs = _transform(oscar)
    fundings = _by_key(snapshot.fundings)
    for key in ("oscar:activity:5", "oscar:activity:6", "oscar:activity:100"):
        assert (fundings[key].amount, fundings[key].currency) == (None, None)
    # A mapped currency without an amount keeps its code.
    assert (fundings["oscar:activity:101"].amount, fundings["oscar:activity:101"].currency) == (
        None,
        "EUR",
    )
    assert _events(logs, "unmapped currency") == [
        {"label": "Couronne", "count": 2, "log_level": "warning"}
    ]


# E03-REQ-21, -22, AD-34: file versions
def test_file_versions_local_and_not_deleted(oscar: OscarDatabase) -> None:
    snapshot, _ = _transform(oscar)
    assert [f.source_key for f in snapshot.file_versions] == [
        "oscar:contractdocument:1",
        "oscar:contractdocument:2",
    ]
    published, draft = snapshot.file_versions
    assert published.funding_key == draft.funding_key == "oscar:activity:2"
    assert published.confidential is False and draft.confidential is False
    assert (published.source_document_type_id, published.source_document_type_label) == (
        "1",
        "Contrat signé",
    )
    assert (draft.source_document_type_id, draft.source_document_type_label) == ("2", "Annexe")
    assert published.source_path == "documents/alpha-contrat-v1.pdf"
    assert (published.file_name, published.mime_type) == ("alpha-contrat.pdf", "application/pdf")
    assert (published.size_bytes, published.version) == (2048, 1)
    assert published.uploaded_at == datetime(2026, 3, 15, 8, 30, tzinfo=UTC)


# AD-20: every record kind sorted by source_key
def test_records_sorted_by_source_key(oscar: OscarDatabase) -> None:
    oscar.execute(
        "INSERT INTO project (id, label) VALUES (10, 'Projet Epsilon');"
        "INSERT INTO activity (id, status, project_id, activitytype_id) VALUES (15, 101, 10, 1);"
        "INSERT INTO contractdocument (id, grant_id, path, location, status) VALUES "
        "(10, 15, 'documents/epsilon.pdf', 'local', 1)"
    )
    snapshot, _ = _transform(oscar)
    for records in (snapshot.projects, snapshot.fundings, snapshot.file_versions):
        keys = [r.source_key for r in records]
        assert keys == sorted(keys)
    assert [f.source_key for f in snapshot.fundings][:3] == [
        "oscar:activity:1",
        "oscar:activity:15",
        "oscar:activity:2",
    ]
    assert [p.source_key for p in snapshot.projects][:2] == [
        "oscar:project:1",
        "oscar:project:10",
    ]


# INV-8: unchanged rows give an equal snapshot
def test_transform_is_deterministic(oscar: OscarDatabase) -> None:
    assert _transform(oscar)[0] == _transform(oscar)[0]


# Logs carry codes, labels and counts, never activity content
def test_logs_carry_no_activity_content(oscar: OscarDatabase) -> None:
    _, logs = _transform(oscar)
    assert logs
    for entry in logs:
        assert set(entry) <= {"event", "log_level", "status", "label", "count"}


# AD-29, AD-35: the only setting
def test_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("COA_PARIS1_ROOT_ACTIVITY_TYPE", raising=False)
    assert Paris1Settings().root_activity_type == ROOT
    monkeypatch.setenv("COA_PARIS1_ROOT_ACTIVITY_TYPE", "ANR")
    assert Paris1Settings().root_activity_type == "ANR"
    monkeypatch.setenv("COA_PARIS1_ROOT_ACTIVITY_TYPE", "  ")
    with pytest.raises(ValidationError, match="must not be blank"):
        Paris1Settings()

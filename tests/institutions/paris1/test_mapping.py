"""`Paris1Plugin.transform` on synthetic Paris 1 rows (E03-REQ-02 to -22, E05-REQ-13 to -22).

Rows are synthetic (INV-4). The expected status table is written out here from the Paris 1
mapping companion, independently of `coa_paris1.mapping`.
"""

from collections.abc import Iterator, Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from coa_paris1 import Paris1Plugin, Paris1Settings, RootActivityTypeError
from coa_paris1.mapping import (
    DEFAULT_ROOT_ACTIVITY_TYPES,
    organisation_code_type,
    split_discipline,
)
from pydantic import ValidationError
from structlog.testing import capture_logs

from coa.oscar import oscar_session
from coa.plugins import TargetSnapshot
from coa.target.records import Identifier, Subject
from coa.target.vocab import (
    FundingIdentifierType,
    OrganisationIdentifierType,
    PersonIdentifierType,
    SubjectScheme,
)
from tests.conftest import OscarDatabase

ROWS_SQL = Path(__file__).with_name("paris1_rows.sql")
ROOTS = ("Subventions", "Appels à projets internes")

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


def _transform(
    oscar: OscarDatabase, roots: Sequence[str] = ROOTS
) -> tuple[TargetSnapshot, list[Any]]:
    with capture_logs() as logs, oscar_session(oscar.settings()) as session:
        snapshot = Paris1Plugin(roots).transform(session)
    return snapshot, logs


def _by_key[R: Any](records: tuple[R, ...]) -> dict[str, R]:
    return {r.source_key: r for r in records}


def _events(logs: list[Any], event: str) -> list[dict[str, Any]]:
    return [{k: v for k, v in e.items() if k != "event"} for e in logs if e["event"] == event]


# E03-REQ-02..04, AD-29: scope
def test_scope_takes_root_subtree_mapped_statuses_with_a_project(oscar: OscarDatabase) -> None:
    snapshot, logs = _transform(oscar)
    assert [f.source_key for f in snapshot.fundings] == [f"oscar:activity:{i}" for i in range(1, 7)]
    assert [p.source_key for p in snapshot.projects if p.kind == "project"] == [
        "oscar:project:1",
        "oscar:project:2",
        "oscar:project:3",
    ]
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
            "VALUES (6, 1, 'Subventions', 11, 12)"
        )
        expected = 2
    else:
        oscar.execute("UPDATE activitytype SET label = 'Subventions (ancien)' WHERE id = 1")
        expected = 0
    with pytest.raises(RootActivityTypeError, match="'Subventions'") as caught:
        _transform(oscar)
    assert caught.value.matches == expected


# E05-REQ-19: every configured label is checked, not only the first
def test_second_root_type_must_match(oscar: OscarDatabase) -> None:
    with pytest.raises(RootActivityTypeError, match="'Absent' matches 0") as caught:
        _transform(oscar, roots=["Subventions", "Absent"])
    assert (caught.value.label, caught.value.matches) == ("Absent", 0)


# E05-REQ-16: the configured labels replace the defaults
def test_a_child_type_as_root_narrows_the_scope(oscar: OscarDatabase) -> None:
    snapshot, _ = _transform(oscar, roots=["ANR"])
    assert [f.source_key for f in snapshot.fundings] == ["oscar:activity:1", "oscar:activity:4"]


# E05-REQ-13, -15: both default roots and their descendants
def test_default_roots_take_internal_calls(oscar: OscarDatabase) -> None:
    oscar.execute(
        "INSERT INTO project (id, label) VALUES (10, 'Projet Epsilon');"
        "INSERT INTO activity (id, status, project_id, activitytype_id) VALUES "
        "(100, 101, 10, 4), (101, 200, 10, 5)"
    )
    with capture_logs(), oscar_session(oscar.settings()) as session:
        snapshot = Paris1Plugin(DEFAULT_ROOT_ACTIVITY_TYPES).transform(session)
    fundings = _by_key(snapshot.fundings)
    # Activities 1 and 4 are under "ANR", 2 under "Subventions" itself.
    assert {f"oscar:activity:{i}" for i in (1, 2, 4, 100, 101)} <= set(fundings)
    for key in ("oscar:activity:100", "oscar:activity:101"):
        assert fundings[key].project_key == "oscar:project:10"
    # Epsilon has internal-call activities only.
    epsilon = _by_key(snapshot.projects)["oscar:project:10"]
    assert (epsilon.name, epsilon.status) == ("Projet Epsilon", "ongoing")


# E05-REQ-13: the project and status rules apply to internal calls too
def test_internal_calls_keep_the_other_scope_rules(oscar: OscarDatabase) -> None:
    baseline, _ = _transform(oscar)
    oscar.execute(
        "INSERT INTO activity (id, status, project_id, activitytype_id) VALUES "
        "(100, 101, NULL, 4), (101, 0, 4, 5), (102, 999, 4, 4), (103, 102, 4, 4)"
    )
    snapshot, logs = _transform(oscar)
    assert snapshot == baseline
    # Status 0: twice under "Subventions", once here; the excluded 102 stays silent.
    assert _events(logs, "activities out of scope") == [
        {"status": 0, "count": 3, "log_level": "info"},
        {"status": 999, "count": 1, "log_level": "info"},
        {"status": "null", "count": 1, "log_level": "info"},
    ]


# E05-REQ-14: a root nested in another root changes nothing
@pytest.mark.parametrize("roots", [["Subventions", "ANR"], ["ANR", "Subventions"]])
def test_nested_roots_give_each_record_once(oscar: OscarDatabase, roots: list[str]) -> None:
    assert _transform(oscar, roots=roots) == _transform(oscar, roots=["Subventions"])


# E05-REQ-21, -22: type exclusions, one line per label, label and count only
def test_type_exclusions_are_logged_per_label(oscar: OscarDatabase) -> None:
    # With 11 (Prestations) and 14 (no type) of the fixture. 101 to 104 are not left out by
    # their type alone: no project, or an unmapped, excluded or null status.
    oscar.execute(
        "INSERT INTO activity (id, status, project_id, activitytype_id) VALUES "
        "(100, 200, 4, 3), (101, 101, NULL, 3), (102, 0, 4, 3), (103, 102, 4, NULL), "
        "(104, NULL, 4, 3), (105, 101, NULL, NULL)"
    )
    _, logs = _transform(oscar)
    assert _events(logs, "activities out of root types") == [
        {"activity_type": "Prestations", "count": 2, "log_level": "info"},
        {"activity_type": "null", "count": 1, "log_level": "info"},
    ]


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
    for records in (
        snapshot.organisations,
        snapshot.persons,
        snapshot.projects,
        snapshot.fundings,
        snapshot.participations,
        snapshot.organisation_roles,
        snapshot.file_versions,
    ):
        keys = [r.source_key for r in records]
        assert keys and keys == sorted(keys)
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
    allowed = {"event", "log_level", "status", "label", "count", "source_key", "activity_type"}
    for entry in logs:
        assert set(entry) <= allowed


# E03-REQ-12, AD-37: work packages
def test_work_packages(oscar: OscarDatabase) -> None:
    snapshot, _ = _transform(oscar)
    packages = [p for p in snapshot.projects if p.kind == "work_package"]
    assert [p.source_key for p in packages] == ["oscar:workpackage:1"]
    (wp,) = packages
    assert (wp.parent_key, wp.code, wp.name) == ("oscar:project:1", "WP1", "Collecte")
    assert wp.description == "Lot synthétique."
    assert (wp.start_date, wp.end_date) == (date(2021, 6, 1), date(2023, 5, 31))
    assert (wp.status, wp.subjects) == (None, ())


def _requesters(snapshot: TargetSnapshot) -> dict[str, Any]:
    return {p.source_key: p for p in snapshot.participations if p.role == "requester"}


# E03-REQ-13, -14, AD-30, AD-31, AD-50: merged participations
def test_merged_participations(oscar: OscarDatabase) -> None:
    snapshot, _ = _transform(oscar)
    keys = [p.source_key for p in snapshot.participations]
    assert [k for k in keys if k.startswith("oscar:participation:")] == [
        "oscar:participation:1:1:principal_investigator",
        "oscar:participation:1:1:project_manager",
        "oscar:participation:1:1:requester:1",
        "oscar:participation:1:1:requester:2",
        "oscar:participation:1:2:project_member",
    ]
    merged = _by_key(snapshot.participations)
    pi, manager, member = (
        merged["oscar:participation:1:1:principal_investigator"],
        merged["oscar:participation:1:1:project_manager"],
        merged["oscar:participation:1:2:project_member"],
    )
    # Activities 1 and 2 merge; projectmember 1, wider, is not read (E05-REQ-09).
    assert (pi.project_key, pi.person_key, pi.role) == (
        "oscar:project:1",
        "oscar:person:1",
        "principal_investigator",
    )
    assert pi.funding_key is None and pi.planned_hours is None
    assert pi.source_role_label == "Responsable scientifique"
    assert (pi.start_date, pi.end_date) == (date(2020, 1, 1), date(2025, 5, 31))
    # 00:30 Paris time is still 1 June, not 31 May in UTC; a null end stays open.
    assert (manager.start_date, manager.end_date) == (date(2021, 6, 1), None)
    assert manager.source_role_label == "Manager de projet"
    assert (member.person_key, member.start_date, member.end_date) == (
        "oscar:person:2",
        None,
        None,
    )
    assert member.source_role_label == "Membre de l'équipe scientifique du projet"


def test_merge_takes_earliest_start_and_latest_end(oscar: OscarDatabase) -> None:
    oscar.execute(
        "INSERT INTO activityperson (id, status, datestart, dateend, person_id, activity_id, "
        "roleobj_id) VALUES (100, 1, '2026-01-01 12:00:00', '2027-01-01 12:00:00', 2, 1, 2)"
    )
    snapshot, _ = _transform(oscar)
    participations = _by_key(snapshot.participations)
    member = participations["oscar:participation:1:2:project_member"]
    # Activity link 4 has no dates: the merged participation stays open on both sides.
    assert (member.start_date, member.end_date) == (None, None)
    oscar.execute(
        "UPDATE activityperson SET datestart = '2024-01-01', dateend = '2025-04-01' WHERE id = 4"
    )
    snapshot, _ = _transform(oscar)
    member = _by_key(snapshot.participations)["oscar:participation:1:2:project_member"]
    assert (member.start_date, member.end_date) == (date(2024, 1, 1), date(2027, 1, 1))


# E05-REQ-06, -07, AD-49: two principal investigators on one activity
def test_two_principal_investigators_request_the_funding(oscar: OscarDatabase) -> None:
    oscar.execute(
        "INSERT INTO activityperson (id, status, datestart, dateend, person_id, activity_id, "
        "roleobj_id) VALUES (100, 1, '2021-06-01 12:00:00', '2025-05-31 12:00:00', 2, 2, 1)"
    )
    snapshot, _ = _transform(oscar)
    requesters = _requesters(snapshot)
    on_activity_2 = sorted(k for k, r in requesters.items() if r.funding_key == "oscar:activity:2")
    assert on_activity_2 == [
        "oscar:participation:1:1:requester:2",
        "oscar:participation:1:2:requester:2",
    ]
    for key in on_activity_2:
        requester = requesters[key]
        assert (requester.project_key, requester.funding_key) == (
            "oscar:project:1",
            "oscar:activity:2",
        )
        assert requester.role == "requester"
        assert requester.source_role_label == "Responsable scientifique"
        assert (requester.start_date, requester.end_date, requester.planned_hours) == (
            None,
            None,
            None,
        )
    assert requesters["oscar:participation:1:2:requester:2"].person_key == "oscar:person:2"
    # E05-REQ-08: each keeps the project-level investigator participation.
    participations = _by_key(snapshot.participations)
    blaise_pi = participations["oscar:participation:1:2:principal_investigator"]
    assert blaise_pi.funding_key is None
    assert (blaise_pi.start_date, blaise_pi.end_date) == (date(2021, 6, 1), date(2025, 5, 31))


# AD-49: several live links of one person on one activity give one requester
def test_repeated_principal_investigator_links_give_one_requester(oscar: OscarDatabase) -> None:
    oscar.execute(
        "INSERT INTO activityperson (id, status, datestart, dateend, person_id, activity_id, "
        "roleobj_id) VALUES (100, 1, '2019-01-01 12:00:00', NULL, 1, 2, 1)"
    )
    snapshot, _ = _transform(oscar)
    assert sorted(_requesters(snapshot)) == [
        "oscar:participation:1:1:requester:1",
        "oscar:participation:1:1:requester:2",
    ]
    requester = _requesters(snapshot)["oscar:participation:1:1:requester:2"]
    assert (requester.start_date, requester.end_date) == (None, None)


# AD-49, E05-REQ-08, -10: one requester per activity, one project-level investigator
def test_one_requester_per_activity_and_one_project_investigator(oscar: OscarDatabase) -> None:
    snapshot, _ = _transform(oscar)
    requesters = _requesters(snapshot)
    # Ada is PI on activities 1 and 2 of project 1.
    assert {k: r.funding_key for k, r in requesters.items()} == {
        "oscar:participation:1:1:requester:1": "oscar:activity:1",
        "oscar:participation:1:1:requester:2": "oscar:activity:2",
    }
    investigators = [p for p in snapshot.participations if p.role == "principal_investigator"]
    project_level = [p for p in investigators if p.source_key.startswith("oscar:participation:")]
    assert [p.source_key for p in project_level] == [
        "oscar:participation:1:1:principal_investigator"
    ]
    assert project_level[0].funding_key is None
    # Only requesters carry a funding key.
    assert {p.source_key for p in snapshot.participations if p.funding_key is not None} == set(
        requesters
    )


# E05-REQ-09, AD-50: projectmember links are not read
def test_project_member_links_are_ignored(oscar: OscarDatabase) -> None:
    oscar.execute(
        "INSERT INTO projectmember (id, status, datestart, dateend, person_id, project_id, "
        "roleobj_id) VALUES (100, 1, '2020-01-01 12:00:00', NULL, 3, 1, 2), "
        "(101, 1, '2018-01-01 12:00:00', '2030-01-01 12:00:00', 2, 1, 2);"
        "UPDATE activityperson SET datestart = '2022-03-01 12:00:00', "
        "dateend = '2024-03-31 12:00:00' WHERE id = 4"
    )
    snapshot, _ = _transform(oscar)
    # Carl has a mapped role on project 1 only: no participation, no person.
    assert not [p for p in snapshot.participations if p.person_key == "oscar:person:3"]
    assert "oscar:person:3" not in {p.source_key for p in snapshot.persons}
    participations = _by_key(snapshot.participations)
    # Ada's and Blaise's dates come from their activity links only.
    ada_pi = participations["oscar:participation:1:1:principal_investigator"]
    assert (ada_pi.start_date, ada_pi.end_date) == (date(2020, 1, 1), date(2025, 5, 31))
    blaise = participations["oscar:participation:1:2:project_member"]
    assert (blaise.start_date, blaise.end_date) == (date(2022, 3, 1), date(2024, 3, 31))


# AD-37, AD-49: dirty principal investigator links give no requester
def test_dirty_principal_investigator_links_give_no_requester(oscar: OscarDatabase) -> None:
    # Links 6 (status 0) and 7 (null person) are PI links on activity 2; add a status 0 one
    # for Blaise.
    oscar.execute(
        "INSERT INTO activityperson (id, status, person_id, activity_id, roleobj_id) "
        "VALUES (100, 0, 2, 2, 1)"
    )
    snapshot, _ = _transform(oscar)
    assert sorted(_requesters(snapshot)) == [
        "oscar:participation:1:1:requester:1",
        "oscar:participation:1:1:requester:2",
    ]


# E03-REQ-15, AD-31, E05-REQ-10: work package participations
def test_work_package_participations(oscar: OscarDatabase) -> None:
    snapshot, _ = _transform(oscar)
    packages = [
        p for p in snapshot.participations if p.source_key.startswith("oscar:workpackageperson:")
    ]
    assert [p.source_key for p in packages] == ["oscar:workpackageperson:1"]
    (ada,) = packages
    assert (ada.project_key, ada.person_key) == ("oscar:workpackage:1", "oscar:person:1")
    # Ada is PI and manager on activity 2: PI comes first.
    assert (ada.role, ada.source_role_label) == (
        "principal_investigator",
        "Responsable scientifique",
    )
    assert ada.funding_key is None
    assert ada.planned_hours == Decimal("120.00")
    assert (ada.start_date, ada.end_date) == (None, None)


def test_work_package_role_priority(oscar: OscarDatabase) -> None:
    oscar.execute(
        "INSERT INTO activityperson (id, status, person_id, activity_id, roleobj_id) "
        "VALUES (100, 1, 2, 2, 3);"
        "INSERT INTO workpackageperson (id, status, workpackage_id, person_id, duration) "
        "VALUES (100, 1, 1, 2, 7)"
    )
    snapshot, _ = _transform(oscar)
    blaise = _by_key(snapshot.participations)["oscar:workpackageperson:100"]
    # Blaise is member and manager on activity 2: manager comes before member.
    assert (blaise.role, blaise.source_role_label) == ("project_manager", "Manager de projet")
    assert blaise.planned_hours == Decimal("7.00")


# E03-REQ-16, AD-32: persons
def test_persons_are_those_participations_reference(oscar: OscarDatabase) -> None:
    snapshot, _ = _transform(oscar)
    assert [p.source_key for p in snapshot.persons] == ["oscar:person:1", "oscar:person:2"]
    ada, blaise = snapshot.persons
    assert (ada.given_name, ada.family_name) == ("Ada", "Lovelace")
    assert ada.identifiers == (Identifier(type=PersonIdentifierType.LOCAL, value="alovelace"),)
    assert (blaise.given_name, blaise.family_name, blaise.identifiers) == ("Blaise", "Pascal", ())


# E03-REQ-17, -18, E05-REQ-05: organisation roles
def test_organisation_roles(oscar: OscarDatabase) -> None:
    snapshot, _ = _transform(oscar)
    assert [r.source_key for r in snapshot.organisation_roles] == [
        "oscar:activityorganization:1",
        "oscar:activityorganization:2",
        "oscar:activityorganization:8",
        "oscar:activityorganization:9",
    ]
    managing, funder, host, tutelle = snapshot.organisation_roles
    # E05-REQ-05: structure roles keep the Oscar label.
    assert [(r.role, r.source_role_label) for r in (managing, host, tutelle)] == [
        ("managing_structure", "Composante de gestion"),
        ("host_structure", "Composante responsable"),
        ("managing_structure", "Tutelle gestionnaire"),
    ]
    for structure in (host, tutelle):
        assert structure.organisation_key == "oscar:organization:12"
        assert (structure.project_key, structure.funding_key) == (
            "oscar:project:1",
            "oscar:activity:2",
        )
    assert (managing.project_key, managing.funding_key) == ("oscar:project:1", "oscar:activity:2")
    assert managing.organisation_key == "oscar:organization:12"
    assert (managing.start_date, managing.end_date) == (date(2021, 6, 1), None)
    # A null status stays.
    assert (funder.role, funder.source_role_label) == ("funder", "Financeur")
    assert funder.organisation_key == "oscar:organization:20"
    assert (funder.start_date, funder.end_date) == (date(2021, 5, 1), date(2025, 5, 31))


# E03-REQ-19, AD-32: organisations
def test_organisations_closure_parents_and_identifiers(oscar: OscarDatabase) -> None:
    snapshot, logs = _transform(oscar)
    organisations = _by_key(snapshot.organisations)
    # Lab 12 brings its parent 11 and grandparent 10; 20 brings 21; 30, 31, 32 stay out.
    assert list(organisations) == [
        "oscar:organization:10",
        "oscar:organization:11",
        "oscar:organization:12",
        "oscar:organization:20",
        "oscar:organization:21",
    ]
    assert organisations["oscar:organization:12"].parent_key == "oscar:organization:11"
    assert organisations["oscar:organization:11"].parent_key == "oscar:organization:10"
    assert organisations["oscar:organization:10"].parent_key is None
    # 20 and 21 parent each other: the lower id loses its parent.
    assert organisations["oscar:organization:20"].parent_key is None
    assert organisations["oscar:organization:21"].parent_key == "oscar:organization:20"
    assert _events(logs, "organisation parent cycle broken") == [
        {"source_key": "oscar:organization:20", "log_level": "warning"}
    ]

    university = organisations["oscar:organization:11"]
    assert (university.name, university.short_name) == ("Université synthétique", "US")
    assert (university.type_label, university.country_code) == ("Université", "FR")
    assert (university.city, university.url) == ("Paris", "https://univ.example.org")
    assert university.identifiers == tuple(
        Identifier(type=OrganisationIdentifierType(kind), value=value)
        for kind, value in [
            ("siret", "12345678900011"),
            ("nns", "200000000X"),
            ("uai", "0750000A"),
            ("vat", "FR00123456789"),
            ("duns", "123456789"),
            ("local", "UNIV"),
        ]
    )
    lab = organisations["oscar:organization:12"]
    assert (lab.name, lab.short_name, lab.type_label, lab.country_code) == (
        "LABO",
        "LABO",
        None,
        None,
    )
    assert lab.identifiers == (Identifier(type=OrganisationIdentifierType.LOCAL, value="U01"),)
    assert organisations["oscar:organization:20"].country_code == "DE"


# E03-REQ-19: `organization.code` mixes UAI, RNSR and LDAP codes; the format gives the type
@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("0750000A", OrganisationIdentifierType.UAI),
        ("200012345X", OrganisationIdentifierType.NNS),
        ("U990", OrganisationIdentifierType.LOCAL),
        ("U99A", OrganisationIdentifierType.LOCAL),
        ("0750000", OrganisationIdentifierType.LOCAL),
        ("X0750000A", OrganisationIdentifierType.LOCAL),
    ],
)
def test_organisation_code_type(code: str, expected: OrganisationIdentifierType) -> None:
    assert organisation_code_type(code) is expected


@pytest.mark.parametrize(
    ("code", "rnsr", "supann", "expected"),
    [
        ("U990", "200012345X", None, [("nns", "200012345X"), ("local", "U990")]),
        ("U990", None, "U990", [("local", "U990")]),
        ("200012345X", "200012345X", None, [("nns", "200012345X")]),
        ("200012345X", None, None, [("nns", "200012345X")]),
    ],
)
def test_organisation_code_identifiers(
    oscar: OscarDatabase,
    code: str,
    rnsr: str | None,
    supann: str | None,
    expected: list[tuple[str, str]],
) -> None:
    def sql(value: str | None) -> str:
        return "NULL" if value is None else f"'{value}'"

    oscar.execute(
        f"UPDATE organization SET code = {sql(code)}, rnsr = {sql(rnsr)}, "
        f"ldapsupanncodeentite = {sql(supann)} WHERE id = 12"
    )
    snapshot, _ = _transform(oscar)
    lab = _by_key(snapshot.organisations)["oscar:organization:12"]
    assert [(i.type.value, i.value) for i in lab.identifiers] == expected


def test_self_parent_is_a_cycle(oscar: OscarDatabase) -> None:
    oscar.execute("UPDATE organization SET parent_id = 10 WHERE id = 10")
    snapshot, logs = _transform(oscar)
    assert _by_key(snapshot.organisations)["oscar:organization:10"].parent_key is None
    assert [e["source_key"] for e in _events(logs, "organisation parent cycle broken")] == [
        "oscar:organization:10",
        "oscar:organization:20",
    ]


# AD-37: dirty link rows leave scope; references all resolve (AD-21)
def test_dirty_links_leave_scope_and_references_resolve(oscar: OscarDatabase) -> None:
    snapshot, _ = _transform(oscar)
    persons = {p.source_key for p in snapshot.persons}
    organisations = {o.source_key for o in snapshot.organisations}
    projects = {p.source_key for p in snapshot.projects}
    fundings = {f.source_key for f in snapshot.fundings}
    assert "oscar:person:4" not in persons and "oscar:person:3" not in persons
    funding_projects = {f.source_key: f.project_key for f in snapshot.fundings}
    for part in snapshot.participations:
        assert part.person_key in persons and part.project_key in projects
        assert part.funding_key is None or part.funding_key in fundings
        # AD-21 cross-tree: a requester's funding belongs to its project.
        if part.funding_key is not None:
            assert funding_projects[part.funding_key] == part.project_key
    for r in snapshot.organisation_roles:
        assert r.organisation_key in organisations and r.project_key in projects
        assert r.funding_key in fundings
    for o in snapshot.organisations:
        assert o.parent_key is None or o.parent_key in organisations
    for p in snapshot.projects:
        assert p.parent_key is None or p.parent_key in projects


# AD-37, E05-REQ-09: projectmember rows give nothing; dirty work package person links leave
# scope; a null status stays
def test_dirty_project_and_work_package_person_links(oscar: OscarDatabase) -> None:
    baseline, _ = _transform(oscar)
    oscar.execute(
        "INSERT INTO projectmember (id, status, person_id, project_id, roleobj_id) VALUES "
        "(100, 1, NULL, 1, 1), (101, 1, 3, 1, NULL), (102, 1, 3, NULL, 1);"
        "INSERT INTO projectmember (id, status, datestart, dateend, person_id, project_id, "
        "roleobj_id) VALUES (103, NULL, '2022-01-01 12:00:00', NULL, 2, 1, 1);"
        "INSERT INTO workpackageperson (id, status, workpackage_id, person_id, duration) VALUES "
        "(100, 1, NULL, 1, 5), (101, NULL, 1, 2, 8)"
    )
    snapshot, _ = _transform(oscar)
    added = {p.source_key for p in snapshot.participations} - {
        p.source_key for p in baseline.participations
    }
    assert added == {"oscar:workpackageperson:101"}
    participations = _by_key(snapshot.participations)
    # Blaise is a project member on activity 2, his only mapped role there.
    assert participations["oscar:workpackageperson:101"].role == "project_member"
    assert [p.source_key for p in snapshot.persons] == ["oscar:person:1", "oscar:person:2"]


# AD-35, E05-REQ-15, -16: the only setting, labels kept untrimmed
def test_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("COA_PARIS1_ROOT_ACTIVITY_TYPE", raising=False)
    monkeypatch.delenv("COA_PARIS1_ROOT_ACTIVITY_TYPES", raising=False)
    assert Paris1Settings().root_activity_types == ROOTS
    monkeypatch.setenv("COA_PARIS1_ROOT_ACTIVITY_TYPES", '["ANR", " Prestations "]')
    assert Paris1Settings().root_activity_types == ("ANR", " Prestations ")
    monkeypatch.setenv("COA_PARIS1_ROOT_ACTIVITY_TYPES", "[]")
    with pytest.raises(ValidationError, match="COA_PARIS1_ROOT_ACTIVITY_TYPES"):
        Paris1Settings()

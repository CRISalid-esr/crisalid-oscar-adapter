"""Snapshot checks before any write (AD-21, E02-REQ-10, INV-8)."""

from dataclasses import replace
from typing import cast

import pytest
from sqlalchemy import Connection

from coa.plugins import TargetSnapshot
from coa.sync import InvalidSnapshotError, TableCounts, plan_refresh
from coa.target.records import (
    FileVersionRecord,
    FundingRecord,
    OrganisationRecord,
    OrganisationRoleRecord,
    ParticipationRecord,
    ProjectRecord,
)
from coa.target.vocab import OrganisationRoleType, ParticipationRole, ProjectKind
from tests.snapshots import two_tree_snapshot

NO_CONN = cast(Connection, None)
"""`plan_refresh` does not use the connection before story 2.2."""


def _plan(snapshot: TargetSnapshot) -> object:
    return plan_refresh(snapshot, NO_CONN, "test-system", 0.2)


def test_valid_snapshot_plans_every_record_as_creation() -> None:
    plan = plan_refresh(two_tree_snapshot(), NO_CONN, "test-system", 0.2)
    assert plan.planned == {
        "organisation": TableCounts(created=2),
        "person": TableCounts(created=1),
        "project": TableCounts(created=3),
        "funding": TableCounts(created=2),
        "participation": TableCounts(created=2),
        "organisation_role": TableCounts(created=1),
        "file_version": TableCounts(created=1),
    }


def test_empty_snapshot_is_valid() -> None:
    plan = plan_refresh(TargetSnapshot(), NO_CONN, "test-system", 0.2)
    assert all(counts == TableCounts() for counts in plan.planned.values())


def test_duplicate_source_key_in_one_type_is_rejected() -> None:
    snapshot = two_tree_snapshot()
    duplicated = replace(snapshot, persons=snapshot.persons * 2)
    with pytest.raises(InvalidSnapshotError, match=r"duplicate source_key 'oscar:person:1'"):
        _plan(duplicated)


def test_same_source_key_in_two_types_is_accepted() -> None:
    snapshot = two_tree_snapshot()
    shared = replace(
        snapshot,
        organisations=(*snapshot.organisations, OrganisationRecord(source_key="oscar:person:1")),
    )
    _plan(shared)


@pytest.mark.parametrize(
    ("field", "record", "attribute"),
    [
        ("organisations", OrganisationRecord(source_key="o9", parent_key="missing"), "parent_key"),
        (
            "projects",
            ProjectRecord(
                source_key="p9", kind=ProjectKind.PROJECT, name="x", parent_key="missing"
            ),
            "parent_key",
        ),
        ("fundings", FundingRecord(source_key="f9", project_key="missing"), "project_key"),
        (
            "participations",
            ParticipationRecord(
                source_key="a9",
                project_key="oscar:project:1",
                person_key="missing",
                role=ParticipationRole.PROJECT_MEMBER,
            ),
            "person_key",
        ),
        (
            "participations",
            ParticipationRecord(
                source_key="a9",
                project_key="oscar:project:1",
                person_key="oscar:person:1",
                funding_key="missing",
                role=ParticipationRole.PROJECT_MEMBER,
            ),
            "funding_key",
        ),
        (
            "organisation_roles",
            OrganisationRoleRecord(
                source_key="r9",
                project_key="oscar:project:1",
                organisation_key="missing",
                role=OrganisationRoleType.BENEFICIARY,
            ),
            "organisation_key",
        ),
        (
            "file_versions",
            FileVersionRecord(source_key="v9", funding_key="missing", source_path="x"),
            "funding_key",
        ),
    ],
)
def test_dangling_reference_is_rejected(field: str, record: object, attribute: str) -> None:
    snapshot = two_tree_snapshot()
    broken = replace(snapshot, **{field: (*getattr(snapshot, field), record)})
    with pytest.raises(InvalidSnapshotError, match=rf"{attribute} 'missing' names no"):
        _plan(broken)


def test_reference_to_a_record_of_another_type_is_rejected() -> None:
    snapshot = two_tree_snapshot()
    funding = FundingRecord(source_key="f9", project_key="oscar:person:1")
    with pytest.raises(InvalidSnapshotError, match="names no project"):
        _plan(replace(snapshot, fundings=(*snapshot.fundings, funding)))


def _project(key: str, parent: str | None) -> ProjectRecord:
    return ProjectRecord(source_key=key, kind=ProjectKind.PROJECT, name=key, parent_key=parent)


@pytest.mark.parametrize(
    "projects",
    [
        (_project("a", "a"),),
        (_project("a", "b"), _project("b", "a")),
        (_project("root", None), _project("a", "c"), _project("b", "a"), _project("c", "b")),
    ],
)
def test_project_parent_cycle_is_rejected(projects: tuple[ProjectRecord, ...]) -> None:
    with pytest.raises(InvalidSnapshotError, match=r"cycle in project\.parent_key"):
        _plan(TargetSnapshot(projects=projects))


def test_organisation_parent_cycle_is_rejected() -> None:
    organisations = (
        OrganisationRecord(source_key="a", parent_key="b"),
        OrganisationRecord(source_key="b", parent_key="a"),
    )
    with pytest.raises(InvalidSnapshotError, match=r"cycle in organisation\.parent_key"):
        _plan(TargetSnapshot(organisations=organisations))


def test_funding_key_in_another_tree_is_rejected() -> None:
    snapshot = two_tree_snapshot()
    crossing = OrganisationRoleRecord(
        source_key="oscar:activityorganization:9",
        project_key="oscar:project:2",
        funding_key="oscar:activity:1",
        organisation_key="oscar:organization:1",
        role=OrganisationRoleType.FUNDER,
    )
    with pytest.raises(InvalidSnapshotError, match="another project tree"):
        _plan(replace(snapshot, organisation_roles=(*snapshot.organisation_roles, crossing)))


def test_participation_funding_key_in_another_tree_is_rejected() -> None:
    snapshot = two_tree_snapshot()
    crossing = ParticipationRecord(
        source_key="oscar:activityperson:9",
        project_key="oscar:workpackage:1",
        funding_key="oscar:activity:2",
        person_key="oscar:person:1",
        role=ParticipationRole.PROJECT_MEMBER,
    )
    with pytest.raises(InvalidSnapshotError, match="another project tree"):
        _plan(replace(snapshot, participations=(*snapshot.participations, crossing)))


def test_funding_of_an_ancestor_in_the_same_tree_is_accepted() -> None:
    # oscar:activityperson:1 sits on the work package and funds through its parent's activity.
    _plan(two_tree_snapshot())

"""Record shapes (E01-REQ-08, AD-16)."""

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from coa.target import records
from coa.target.records import (
    FileVersionRecord,
    FundingRecord,
    Identifier,
    OrganisationRecord,
    OrganisationRoleRecord,
    ParticipationRecord,
    PersonRecord,
    ProjectRecord,
    Subject,
)
from coa.target.tables import TARGET_TABLES
from coa.target.vocab import (
    FundingIdentifierType,
    OrganisationIdentifierType,
    PersonIdentifierType,
    ProjectKind,
    SubjectScheme,
)

VALID: dict[type[BaseModel], dict[str, Any]] = {
    ProjectRecord: {
        "source_key": "oscar:project:1",
        "kind": "work_package",
        "name": "Work package 3",
        "parent_key": "oscar:project:0",
        "code": "WP3",
        "status": "ongoing",
        "start_date": date(2026, 1, 1),
        "subjects": [{"scheme": "erc", "code": "SH1", "label": "Economics"}],
    },
    FundingRecord: {
        "source_key": "oscar:activity:1",
        "project_key": "oscar:project:1",
        "status": "granted",
        "amount": Decimal("1000.50"),
        "currency": "EUR",
        "identifiers": [{"type": "grant_number", "value": "ANR-26-XXXX"}],
    },
    PersonRecord: {
        "source_key": "oscar:person:1",
        "given_name": "Ada",
        "identifiers": [{"type": "local", "value": "alogin"}],
    },
    OrganisationRecord: {
        "source_key": "oscar:organization:1",
        "name": "Laboratory",
        "country_code": "FR",
        "identifiers": [{"type": "nns", "value": "200012345X"}],
    },
    ParticipationRecord: {
        "source_key": "oscar:activityperson:1",
        "project_key": "oscar:project:1",
        "person_key": "oscar:person:1",
        "role": "principal_investigator",
        "planned_hours": Decimal("12.50"),
    },
    OrganisationRoleRecord: {
        "source_key": "oscar:activityorganization:1",
        "project_key": "oscar:project:1",
        "organisation_key": "oscar:organization:1",
        "funding_key": "oscar:activity:1",
        "role": "funder",
    },
    FileVersionRecord: {
        "source_key": "oscar:contractdocument:1",
        "funding_key": "oscar:activity:1",
        "source_path": "documents/1.pdf",
        "uploaded_at": datetime(2026, 1, 1, 9, 30, tzinfo=UTC),
    },
}


def test_one_record_per_target_table() -> None:
    exported = {name for name in records.__all__ if name.endswith("Record")}
    expected = {
        "".join(part.capitalize() for part in table.name.split("_")) + "Record"
        for table in TARGET_TABLES
    }
    assert exported == expected
    assert set(VALID) == {getattr(records, name) for name in exported}


@pytest.mark.parametrize("record", list(VALID), ids=lambda r: r.__name__)
def test_valid_record(record: type[BaseModel]) -> None:
    instance = record.model_validate(VALID[record])
    assert instance.model_dump()["source_key"] == VALID[record]["source_key"]


def test_lists_are_tuples_of_typed_items() -> None:
    project = ProjectRecord.model_validate(VALID[ProjectRecord])
    assert project.kind is ProjectKind.WORK_PACKAGE
    assert project.subjects == (Subject(scheme=SubjectScheme.ERC, code="SH1", label="Economics"),)
    person = PersonRecord.model_validate(VALID[PersonRecord])
    assert person.identifiers == (Identifier(type=PersonIdentifierType.LOCAL, value="alogin"),)
    assert PersonRecord(source_key="oscar:person:2").identifiers == ()


@pytest.mark.parametrize("record", list(VALID), ids=lambda r: r.__name__)
@pytest.mark.parametrize(
    "field",
    ["unexpected", "source_system", "created_at", "updated_at", "deleted_at", "fingerprint"],
)
def test_extra_or_bookkeeping_field_is_refused(record: type[BaseModel], field: str) -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        record.model_validate({**VALID[record], field: "x"})


@pytest.mark.parametrize(
    ("record", "field", "value"),
    [
        (ProjectRecord, "kind", "programme"),
        (ProjectRecord, "status", "unknown"),
        (FundingRecord, "status", "unknown"),
        (ParticipationRecord, "role", "funder"),
        (OrganisationRoleRecord, "role", "project_member"),
        (ProjectRecord, "subjects", [{"scheme": "mesh", "label": "x"}]),
        (FundingRecord, "identifiers", [{"type": "orcid", "value": "x"}]),
        (PersonRecord, "identifiers", [{"type": "ror", "value": "x"}]),
        (OrganisationRecord, "identifiers", [{"type": "orcid", "value": "x"}]),
    ],
)
def test_wrong_vocabulary_is_refused(record: type[BaseModel], field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        record.model_validate({**VALID[record], field: value})


def test_naive_instant_is_refused() -> None:
    with pytest.raises(ValidationError, match="timezone"):
        FileVersionRecord.model_validate(
            {**VALID[FileVersionRecord], "uploaded_at": datetime(2026, 1, 1, 9, 30)}
        )


@pytest.mark.parametrize(
    "missing",
    [
        (ProjectRecord, "kind"),
        (ProjectRecord, "name"),
        (FundingRecord, "project_key"),
        (ParticipationRecord, "project_key"),
        (ParticipationRecord, "person_key"),
        (ParticipationRecord, "role"),
        (OrganisationRoleRecord, "project_key"),
        (OrganisationRoleRecord, "organisation_key"),
        (OrganisationRoleRecord, "role"),
        (FileVersionRecord, "funding_key"),
        (FileVersionRecord, "source_path"),
        (PersonRecord, "source_key"),
    ],
)
def test_required_field_is_enforced(missing: tuple[type[BaseModel], str]) -> None:
    record, field = missing
    data = {k: v for k, v in VALID[record].items() if k != field}
    with pytest.raises(ValidationError, match="Field required"):
        record.model_validate(data)


@pytest.mark.parametrize("record", list(VALID), ids=lambda r: r.__name__)
def test_record_is_immutable(record: type[BaseModel]) -> None:
    instance = record.model_validate(VALID[record])
    with pytest.raises(ValidationError, match="frozen"):
        instance.source_key = "other"  # type: ignore[attr-defined]


def test_identifier_is_immutable() -> None:
    identifier = Identifier(type=FundingIdentifierType.LOCAL, value="1")
    with pytest.raises(ValidationError, match="frozen"):
        identifier.value = "2"


def test_identifier_vocabulary_is_per_record() -> None:
    organisation = OrganisationRecord(
        source_key="oscar:organization:2",
        identifiers=(Identifier(type=OrganisationIdentifierType.VAT, value="FR00123456789"),),
    )
    assert organisation.identifiers[0].type is OrganisationIdentifierType.VAT

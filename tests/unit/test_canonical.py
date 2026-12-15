"""Canonical form and fingerprint (AD-22, E02-REQ-11)."""

import hashlib
import json
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal

from coa.sync import canonical_form, fingerprint
from coa.target.records import (
    FileVersionRecord,
    FundingRecord,
    Identifier,
    OrganisationRecord,
    ProjectRecord,
    Subject,
)
from coa.target.vocab import (
    FundingIdentifierType,
    OrganisationIdentifierType,
    ProjectKind,
    SubjectScheme,
)

SIRET = OrganisationIdentifierType.SIRET
NNS = OrganisationIdentifierType.NNS


def _organisation(*identifiers: tuple[OrganisationIdentifierType, str]) -> OrganisationRecord:
    return OrganisationRecord(
        source_key="oscar:organization:1",
        name="Org",
        identifiers=tuple(Identifier(type=t, value=v) for t, v in identifiers),
    )


def _project(*subjects: Subject) -> ProjectRecord:
    return ProjectRecord(
        source_key="oscar:project:1", kind=ProjectKind.PROJECT, name="P", subjects=subjects
    )


def test_identifier_order_does_not_change_form_or_fingerprint() -> None:
    a = _organisation((SIRET, "2"), (NNS, "9"), (SIRET, "1"))
    b = _organisation((SIRET, "1"), (SIRET, "2"), (NNS, "9"))
    assert canonical_form(a) == canonical_form(b)
    assert fingerprint(a) == fingerprint(b)
    assert canonical_form(a)["identifiers"] == [
        {"type": "nns", "value": "9"},
        {"type": "siret", "value": "1"},
        {"type": "siret", "value": "2"},
    ]


def test_subject_order_does_not_change_form_or_fingerprint() -> None:
    one = Subject(scheme=SubjectScheme.ERC, code="SH2", label="B")
    two = Subject(scheme=SubjectScheme.ERC, code=None, label="A")
    three = Subject(scheme=SubjectScheme.KEYWORD, label="kw")
    a, b = _project(three, one, two), _project(two, three, one)
    assert canonical_form(a) == canonical_form(b)
    assert fingerprint(a) == fingerprint(b)
    assert [s["label"] for s in canonical_form(a)["subjects"]] == ["A", "B", "kw"]


def test_datetime_offset_does_not_change_form_or_fingerprint() -> None:
    paris = timezone(timedelta(hours=2))
    a, b = (
        FileVersionRecord(
            source_key="oscar:contractdocument:1",
            funding_key="f",
            source_path="p",
            uploaded_at=uploaded_at,
        )
        for uploaded_at in (
            datetime(2026, 7, 1, 12, 0, tzinfo=paris),
            datetime(2026, 7, 1, 10, 0, tzinfo=UTC),
        )
    )
    assert canonical_form(a) == canonical_form(b)
    assert fingerprint(a) == fingerprint(b)
    assert canonical_form(a)["uploaded_at"].utcoffset() == timedelta(0)


def test_form_holds_plain_values() -> None:
    record = FundingRecord(
        source_key="oscar:activity:1",
        project_key="oscar:project:1",
        start_date=date(2026, 1, 1),
        amount=Decimal("12.50"),
        currency="EUR",
        identifiers=(Identifier(type=FundingIdentifierType.LOCAL, value="X"),),
    )
    form = canonical_form(record)
    assert type(form["identifiers"]) is list
    assert type(form["identifiers"][0]["type"]) is str
    assert form["start_date"] == date(2026, 1, 1)
    assert form["amount"] == Decimal("12.50")
    assert set(form) == set(FundingRecord.model_fields)


def test_fingerprint_is_sha256_of_compact_sorted_json() -> None:
    record = FundingRecord(
        source_key="oscar:activity:1",
        project_key="oscar:project:é",
        start_date=date(2026, 1, 2),
        amount=Decimal("12.50"),
        currency="EUR",
    )
    expected_json = (
        '{"amount":"12.50","currency":"EUR","end_date":null,"identifiers":[],"name":null,'
        '"project_key":"oscar:project:é","source_key":"oscar:activity:1",'
        '"source_status_label":null,"start_date":"2026-01-02","status":null}'
    )
    expected = hashlib.sha256(expected_json.encode("utf-8")).hexdigest()
    assert fingerprint(record) == expected
    assert len(expected) == 64
    assert json.loads(expected_json)["project_key"] == "oscar:project:é"


def test_datetime_serialised_as_utc_iso() -> None:
    record = FileVersionRecord(
        source_key="k",
        funding_key="f",
        source_path="p",
        uploaded_at=datetime(2026, 7, 1, 12, 0, tzinfo=timezone(timedelta(hours=2))),
    )
    form = canonical_form(record)
    serialized = json.dumps(form, sort_keys=True, default=lambda v: v.isoformat())
    assert '"uploaded_at": "2026-07-01T10:00:00+00:00"' in serialized


def test_any_value_change_changes_fingerprint() -> None:
    a = _organisation((SIRET, "1"))
    b = a.model_copy(update={"name": "Other"})
    c = a.model_copy(update={"source_key": "oscar:organization:2"})
    assert len({fingerprint(a), fingerprint(b), fingerprint(c)}) == 3

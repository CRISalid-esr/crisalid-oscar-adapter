"""Synthetic snapshots shared by the sync tests (INV-4)."""

from datetime import UTC, date, datetime
from decimal import Decimal

from coa.plugins import TargetSnapshot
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
from coa.target.vocab import (
    OrganisationIdentifierType,
    OrganisationRoleType,
    ParticipationRole,
    PersonIdentifierType,
    ProjectKind,
    SubjectScheme,
)


def two_tree_snapshot(*, second_tree_amount_without_currency: bool = False) -> TargetSnapshot:
    """Two project trees, `oscar:project:1` (with a work package) and `oscar:project:2`.

    With `second_tree_amount_without_currency`, the funding of the second tree breaks the
    `funding_currency_check` constraint, so its tree transaction fails in the database.
    """
    return TargetSnapshot(
        organisations=(
            OrganisationRecord(
                source_key="oscar:organization:1",
                name="Université Exemple",
                identifiers=(
                    Identifier(type=OrganisationIdentifierType.SIRET, value="00000000000001"),
                ),
            ),
            OrganisationRecord(
                source_key="oscar:organization:2",
                parent_key="oscar:organization:1",
                name="Laboratoire Exemple",
            ),
        ),
        persons=(
            PersonRecord(
                source_key="oscar:person:1",
                given_name="Alice",
                identifiers=(Identifier(type=PersonIdentifierType.LOCAL, value="aexemple"),),
            ),
        ),
        projects=(
            ProjectRecord(
                source_key="oscar:project:2",
                kind=ProjectKind.PROJECT,
                name="Beta",
            ),
            ProjectRecord(
                source_key="oscar:project:1",
                kind=ProjectKind.PROJECT,
                name="Alpha",
                subjects=(
                    Subject(scheme=SubjectScheme.LOCAL, code="D2", label="Two"),
                    Subject(scheme=SubjectScheme.ERC, code="SH1", label="One"),
                ),
            ),
            ProjectRecord(
                source_key="oscar:workpackage:1",
                kind=ProjectKind.WORK_PACKAGE,
                parent_key="oscar:project:1",
                code="WP1",
                name="WP 1",
                start_date=date(2026, 2, 1),
            ),
        ),
        fundings=(
            FundingRecord(
                source_key="oscar:activity:1",
                project_key="oscar:project:1",
                amount=Decimal("1000.50"),
                currency="EUR",
            ),
            FundingRecord(
                source_key="oscar:activity:2",
                project_key="oscar:project:2",
                amount=Decimal("10.00") if second_tree_amount_without_currency else None,
            ),
        ),
        participations=(
            ParticipationRecord(
                source_key="oscar:activityperson:1",
                project_key="oscar:workpackage:1",
                funding_key="oscar:activity:1",
                person_key="oscar:person:1",
                role=ParticipationRole.PRINCIPAL_INVESTIGATOR,
            ),
            ParticipationRecord(
                source_key="oscar:activityperson:2",
                project_key="oscar:project:2",
                person_key="oscar:person:1",
                role=ParticipationRole.PROJECT_MEMBER,
            ),
        ),
        organisation_roles=(
            OrganisationRoleRecord(
                source_key="oscar:activityorganization:1",
                project_key="oscar:project:1",
                funding_key="oscar:activity:1",
                organisation_key="oscar:organization:2",
                role=OrganisationRoleType.FUNDER,
            ),
        ),
        file_versions=(
            FileVersionRecord(
                source_key="oscar:contractdocument:1",
                funding_key="oscar:activity:1",
                source_path="documents/alpha.pdf",
                uploaded_at=datetime(2026, 3, 15, 8, 30, tzinfo=UTC),
            ),
        ),
    )

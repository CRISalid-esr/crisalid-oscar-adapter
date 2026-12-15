"""Test-only institution plugin `stub` (AD-27, E02-REQ-25).

Reads the fixture Oscar tables through `coa.oscar` and returns one record per row of
organization, person, project, activity (as funding), workpackage (as a `work_package`
child of its activity's project), activityperson, activityorganization and
contractdocument. Its mapping rules are deliberately minimal; they belong to no institution.
"""

from collections.abc import Iterable
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from coa.oscar import (
    Activity,
    ActivityOrganization,
    ActivityPerson,
    ContractDocument,
    Organization,
    Person,
    Project,
    WorkPackage,
)
from coa.plugins import InstitutionPlugin, TargetSnapshot
from coa.target.records import (
    FileVersionRecord,
    FundingRecord,
    Identifier,
    OrganisationRecord,
    OrganisationRoleRecord,
    ParticipationRecord,
    PersonRecord,
    ProjectRecord,
)
from coa.target.vocab import (
    FundingIdentifierType,
    OrganisationIdentifierType,
    OrganisationRoleType,
    ParticipationRole,
    PersonIdentifierType,
    ProjectKind,
)

__all__ = ["StubPlugin", "create_plugin"]

_CURRENCY_CODES = {"€": "EUR", "$": "USD", "£": "GBP"}
_CENT = Decimal("0.01")


def _key(entity: str, oscar_id: int | None) -> str | None:
    return None if oscar_id is None else f"oscar:{entity}:{oscar_id}"


def _required_key(entity: str, oscar_id: int | None) -> str:
    if oscar_id is None:
        raise ValueError(f"missing {entity} id")
    return f"oscar:{entity}:{oscar_id}"


class StubPlugin:
    """Maps every fixture row; skips activities without a project."""

    def transform(self, session: Session) -> TargetSnapshot:
        activities = {a.id: a for a in session.scalars(select(Activity).order_by(Activity.id))}
        project_of = {
            a.id: _required_key("project", a.project_id)
            for a in activities.values()
            if a.project_id is not None
        }
        return TargetSnapshot(
            organisations=tuple(self._organisations(session)),
            persons=tuple(self._persons(session)),
            projects=tuple(self._projects(session, project_of)),
            fundings=tuple(self._fundings(activities.values())),
            participations=tuple(self._participations(session, project_of)),
            organisation_roles=tuple(self._organisation_roles(session, project_of)),
            file_versions=tuple(self._file_versions(session, project_of)),
        )

    def _organisations(self, session: Session) -> list[OrganisationRecord]:
        records = []
        for o in session.scalars(select(Organization).order_by(Organization.id)):
            identifiers = [
                Identifier(type=kind, value=value.strip())
                for kind, value in (
                    (OrganisationIdentifierType.SIRET, o.siret),
                    (OrganisationIdentifierType.NNS, o.rnsr),
                )
                if value and value.strip()
            ]
            records.append(
                OrganisationRecord(
                    source_key=_required_key("organization", o.id),
                    parent_key=_key("organization", o.parent_id),
                    name=o.fullname or o.shortname,
                    short_name=o.shortname,
                    type_label=o.typeobj.label if o.typeobj else None,
                    country_code=o.codepays,
                    city=o.city,
                    url=o.url,
                    identifiers=tuple(identifiers),
                )
            )
        return records

    def _persons(self, session: Session) -> list[PersonRecord]:
        return [
            PersonRecord(
                source_key=_required_key("person", p.id),
                given_name=p.firstname,
                family_name=p.lastname,
                identifiers=(
                    (Identifier(type=PersonIdentifierType.LOCAL, value=p.ladaplogin.strip()),)
                    if p.ladaplogin
                    else ()
                ),
            )
            for p in session.scalars(select(Person).order_by(Person.id))
        ]

    def _projects(self, session: Session, project_of: dict[int, str]) -> list[ProjectRecord]:
        records = [
            ProjectRecord(
                source_key=_required_key("project", p.id),
                kind=ProjectKind.PROJECT,
                name=p.label,
                code=p.code,
                acronym=p.acronym,
                description=p.description,
            )
            for p in session.scalars(select(Project).order_by(Project.id))
        ]
        for wp in session.scalars(select(WorkPackage).order_by(WorkPackage.id)):
            if wp.activity_id not in project_of:
                continue
            records.append(
                ProjectRecord(
                    source_key=_required_key("workpackage", wp.id),
                    kind=ProjectKind.WORK_PACKAGE,
                    parent_key=project_of[wp.activity_id],
                    code=wp.code,
                    name=wp.label,
                    description=wp.description,
                    start_date=wp.datestart,
                    end_date=wp.dateend,
                )
            )
        return records

    def _fundings(self, activities: Iterable[Activity]) -> list[FundingRecord]:
        records = []
        for a in activities:
            if a.project_id is None:
                continue
            currency = _CURRENCY_CODES.get(a.currency.symbol) if a.currency else None
            amount = Decimal(str(a.amount)).quantize(_CENT) if a.amount is not None else None
            records.append(
                FundingRecord(
                    source_key=_required_key("activity", a.id),
                    project_key=_required_key("project", a.project_id),
                    name=a.label,
                    start_date=a.datestart,
                    end_date=a.dateend,
                    amount=amount if currency else None,
                    currency=currency if amount is not None else None,
                    identifiers=(
                        (Identifier(type=FundingIdentifierType.LOCAL, value=a.oscarnum),)
                        if a.oscarnum
                        else ()
                    ),
                )
            )
        return records

    def _participations(
        self, session: Session, project_of: dict[int, str]
    ) -> list[ParticipationRecord]:
        records = []
        for link in session.scalars(select(ActivityPerson).order_by(ActivityPerson.id)):
            if link.activity_id not in project_of or link.person_id is None:
                continue
            principal = link.roleobj is not None and link.roleobj.principal
            records.append(
                ParticipationRecord(
                    source_key=_required_key("activityperson", link.id),
                    project_key=project_of[link.activity_id],
                    funding_key=_required_key("activity", link.activity_id),
                    person_key=_required_key("person", link.person_id),
                    role=(
                        ParticipationRole.PRINCIPAL_INVESTIGATOR
                        if principal
                        else ParticipationRole.PROJECT_MEMBER
                    ),
                    source_role_label=link.roleobj.role_id if link.roleobj else link.role,
                    start_date=link.datestart.date() if link.datestart else None,
                    end_date=link.dateend.date() if link.dateend else None,
                )
            )
        return records

    def _organisation_roles(
        self, session: Session, project_of: dict[int, str]
    ) -> list[OrganisationRoleRecord]:
        records = []
        for link in session.scalars(select(ActivityOrganization).order_by(ActivityOrganization.id)):
            if link.activity_id not in project_of or link.organization_id is None:
                continue
            label = link.roleobj.label if link.roleobj else link.role
            funder = label is not None and "financeur" in label.lower()
            records.append(
                OrganisationRoleRecord(
                    source_key=_required_key("activityorganization", link.id),
                    project_key=project_of[link.activity_id],
                    funding_key=_required_key("activity", link.activity_id) if funder else None,
                    organisation_key=_required_key("organization", link.organization_id),
                    role=(
                        OrganisationRoleType.FUNDER
                        if funder
                        else OrganisationRoleType.ASSOCIATED_PARTNER
                    ),
                    source_role_label=label,
                    start_date=link.datestart.date() if link.datestart else None,
                    end_date=link.dateend.date() if link.dateend else None,
                )
            )
        return records

    def _file_versions(
        self, session: Session, project_of: dict[int, str]
    ) -> list[FileVersionRecord]:
        return [
            FileVersionRecord(
                source_key=_required_key("contractdocument", d.id),
                funding_key=_required_key("activity", d.grant_id),
                source_path=d.path,
                file_name=d.filename,
                mime_type=d.filetypemime,
                size_bytes=d.filesize,
                version=d.version,
                uploaded_at=d.dateupdoad,
                confidential=bool(d.private),
                source_document_type_id=(
                    str(d.typedocument_id) if d.typedocument_id is not None else None
                ),
                source_document_type_label=d.typedocument.label if d.typedocument else None,
            )
            for d in session.scalars(select(ContractDocument).order_by(ContractDocument.id))
            if d.grant_id in project_of and d.location == "local"
        ]


def create_plugin() -> InstitutionPlugin:
    """Entry point `stub` of group `coa.institutions`."""
    return StubPlugin()

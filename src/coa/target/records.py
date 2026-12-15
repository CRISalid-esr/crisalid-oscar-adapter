"""Records a plugin returns, one per target table (AD-16).

A record holds `source_key`, the business columns of its table and the `*_key` references
to other records. It holds no `source_system` and no bookkeeping: `coa.sync` writes those.
"""

from datetime import date
from decimal import Decimal
from enum import StrEnum

from pydantic import AwareDatetime, BaseModel, ConfigDict

from coa.target.vocab import (
    FundingIdentifierType,
    FundingStatus,
    OrganisationIdentifierType,
    OrganisationRoleType,
    ParticipationRole,
    PersonIdentifierType,
    ProjectKind,
    ProjectStatus,
    SubjectScheme,
)

__all__ = [
    "FileVersionRecord",
    "FundingRecord",
    "Identifier",
    "OrganisationRecord",
    "OrganisationRoleRecord",
    "ParticipationRecord",
    "PersonRecord",
    "ProjectRecord",
    "Subject",
]


class Identifier[T: StrEnum](BaseModel):
    """One `{type, value}` entry of an `identifiers` column (AD-14)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    type: T
    value: str


class Subject(BaseModel):
    """One entry of `project.subjects`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    scheme: SubjectScheme
    code: str | None = None
    label: str


class _Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    source_key: str


class ProjectRecord(_Record):
    """A row of `coa.project`: a project, work package or task."""

    kind: ProjectKind
    name: str
    parent_key: str | None = None
    code: str | None = None
    acronym: str | None = None
    description: str | None = None
    status: ProjectStatus | None = None
    source_status_label: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    subjects: tuple[Subject, ...] = ()


class FundingRecord(_Record):
    """A row of `coa.funding`: one funding application and its award."""

    project_key: str
    name: str | None = None
    status: FundingStatus | None = None
    source_status_label: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    amount: Decimal | None = None
    currency: str | None = None
    identifiers: tuple[Identifier[FundingIdentifierType], ...] = ()


class PersonRecord(_Record):
    """A row of `coa.person`."""

    given_name: str | None = None
    family_name: str | None = None
    identifiers: tuple[Identifier[PersonIdentifierType], ...] = ()


class OrganisationRecord(_Record):
    """A row of `coa.organisation`."""

    parent_key: str | None = None
    name: str | None = None
    short_name: str | None = None
    type_label: str | None = None
    country_code: str | None = None
    city: str | None = None
    url: str | None = None
    identifiers: tuple[Identifier[OrganisationIdentifierType], ...] = ()


class ParticipationRecord(_Record):
    """A row of `coa.participation`: a person's role on a project."""

    project_key: str
    person_key: str
    role: ParticipationRole
    funding_key: str | None = None
    source_role_label: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    planned_hours: Decimal | None = None


class OrganisationRoleRecord(_Record):
    """A row of `coa.organisation_role`: an organisation's role on a project."""

    project_key: str
    organisation_key: str
    role: OrganisationRoleType
    funding_key: str | None = None
    source_role_label: str | None = None
    start_date: date | None = None
    end_date: date | None = None


class FileVersionRecord(_Record):
    """A row of `coa.file_version`: one attached file version."""

    funding_key: str
    source_path: str
    file_name: str | None = None
    mime_type: str | None = None
    size_bytes: int | None = None
    version: int | None = None
    uploaded_at: AwareDatetime | None = None
    confidential: bool = False
    source_document_type_id: str | None = None
    source_document_type_label: str | None = None

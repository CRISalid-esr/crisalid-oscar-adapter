"""Read-only Oscar access: mapped classes, session and document files (AD-7, AD-23, AD-26).

Imports nothing else from `coa`.
"""

from coa.oscar.documents import DocumentPathError, open_document
from coa.oscar.model import (
    Activity,
    ActivityDiscipline,
    ActivityOrganization,
    ActivityPerson,
    ActivityType,
    ContractDocument,
    Currency,
    Discipline,
    Organization,
    OrganizationRole,
    OrganizationType,
    OscarBase,
    Person,
    Project,
    ProjectDiscipline,
    ProjectMember,
    ProjectPartner,
    Role,
    TypeDocument,
    WorkPackage,
    WorkPackagePerson,
)
from coa.oscar.session import oscar_session
from coa.oscar.settings import OscarSettings
from coa.oscar.types import OscarTimestamp

__all__ = [
    "Activity",
    "ActivityDiscipline",
    "ActivityOrganization",
    "ActivityPerson",
    "ActivityType",
    "ContractDocument",
    "Currency",
    "Discipline",
    "DocumentPathError",
    "Organization",
    "OrganizationRole",
    "OrganizationType",
    "OscarBase",
    "OscarSettings",
    "OscarTimestamp",
    "Person",
    "Project",
    "ProjectDiscipline",
    "ProjectMember",
    "ProjectPartner",
    "Role",
    "TypeDocument",
    "WorkPackage",
    "WorkPackagePerson",
    "open_document",
    "oscar_session",
]

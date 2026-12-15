"""Read-only SQLAlchemy model of the Oscar tables COA uses (AD-23).

Each class maps only the columns some plugin or `coa` uses; `tests/fixtures/oscar_schema.sql`
holds exactly the same tables and columns. Table and column names follow Doctrine's default
naming in the Oscar entities (`module/Oscar/src/Oscar/Entity/`): lowercase class and property
names, `<property>_id` for a many-to-one. Attributes keep the Oscar column names.

Doctrine types map as: `string` to `String`, `text` and `object` to `Text`, `date` to `Date`,
`datetime` to `OscarTimestamp`, `float` to `Double`. Serialized PHP (`object`) columns stay
`str`; the plugin decodes them. Every relationship is `viewonly=True`.
"""

from datetime import date, datetime

from sqlalchemy import Boolean, Date, Double, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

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
    "Organization",
    "OrganizationRole",
    "OrganizationType",
    "OscarBase",
    "Person",
    "Project",
    "ProjectDiscipline",
    "ProjectMember",
    "ProjectPartner",
    "Role",
    "TypeDocument",
    "WorkPackage",
    "WorkPackagePerson",
]


class OscarBase(DeclarativeBase):
    """Declarative base of the Oscar read model; its `metadata` is never created."""


class _Trackable:
    """Columns of Oscar's `TraitTrackable` that COA maps. `status = 0` is the legacy delete."""

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    status: Mapped[int | None] = mapped_column(Integer)
    datecreated: Mapped[datetime | None] = mapped_column(OscarTimestamp)
    dateupdated: Mapped[datetime | None] = mapped_column(OscarTimestamp)
    datedeleted: Mapped[datetime | None] = mapped_column(OscarTimestamp)


class _RoleLink(_Trackable):
    """Columns of Oscar's `TraitRole` (`roleobj_id` is the role that counts)."""

    main: Mapped[bool | None] = mapped_column(Boolean)
    role: Mapped[str | None] = mapped_column(String(255))
    datestart: Mapped[datetime | None] = mapped_column(OscarTimestamp)
    dateend: Mapped[datetime | None] = mapped_column(OscarTimestamp)


class Discipline(OscarBase):
    __tablename__ = "discipline"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    label: Mapped[str] = mapped_column(String(128))
    centaureid: Mapped[str | None] = mapped_column(String(10))


class ActivityDiscipline(OscarBase):
    """Link of an activity to a discipline (Doctrine many-to-many join table)."""

    __tablename__ = "activity_discipline"

    activity_id: Mapped[int] = mapped_column(ForeignKey("activity.id"), primary_key=True)
    discipline_id: Mapped[int] = mapped_column(ForeignKey("discipline.id"), primary_key=True)


class ProjectDiscipline(OscarBase):
    """Link of a project to a discipline (Doctrine many-to-many join table)."""

    __tablename__ = "project_discipline"

    project_id: Mapped[int] = mapped_column(ForeignKey("project.id"), primary_key=True)
    discipline_id: Mapped[int] = mapped_column(ForeignKey("discipline.id"), primary_key=True)


class Role(OscarBase):
    """A person role (`Role` entity, table `user_role`)."""

    __tablename__ = "user_role"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    role_id: Mapped[str] = mapped_column(String(255))
    principal: Mapped[bool] = mapped_column(Boolean)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("user_role.id"))

    parent: Mapped[Role | None] = relationship(remote_side="Role.id", viewonly=True)


class OrganizationRole(_Trackable, OscarBase):
    __tablename__ = "organizationrole"

    label: Mapped[str] = mapped_column(String(255))
    principal: Mapped[bool] = mapped_column(Boolean)


class OrganizationType(_Trackable, OscarBase):
    __tablename__ = "organizationtype"

    label: Mapped[str | None] = mapped_column(String(255))
    root_id: Mapped[int | None] = mapped_column(ForeignKey("organizationtype.id"))

    root: Mapped[OrganizationType | None] = relationship(
        remote_side="OrganizationType.id", viewonly=True
    )


class ActivityType(_Trackable, OscarBase):
    __tablename__ = "activitytype"

    label: Mapped[str | None] = mapped_column(String(255))
    lft: Mapped[int] = mapped_column(Integer)
    rgt: Mapped[int] = mapped_column(Integer)


class TypeDocument(_Trackable, OscarBase):
    __tablename__ = "typedocument"

    label: Mapped[str] = mapped_column(String(255))


class Currency(_Trackable, OscarBase):
    """An Oscar currency: a label and a symbol, no ISO code."""

    __tablename__ = "currency"

    label: Mapped[str] = mapped_column(String(20))
    symbol: Mapped[str] = mapped_column(String(4))


class Person(_Trackable, OscarBase):
    __tablename__ = "person"

    firstname: Mapped[str | None] = mapped_column(String(255))
    lastname: Mapped[str | None] = mapped_column(String(255))
    email: Mapped[str | None] = mapped_column(String(255))
    ladaplogin: Mapped[str | None] = mapped_column(String(255))


class Organization(_Trackable, OscarBase):
    __tablename__ = "organization"

    fullname: Mapped[str | None] = mapped_column(String(255))
    shortname: Mapped[str | None] = mapped_column(String(128))
    code: Mapped[str | None] = mapped_column(String(255))
    city: Mapped[str | None] = mapped_column(String(255))
    codepays: Mapped[str | None] = mapped_column(String(2))
    url: Mapped[str | None] = mapped_column(String(255))
    rnsr: Mapped[str | None] = mapped_column(String(255))
    siret: Mapped[str | None] = mapped_column(String(255))
    tvaintra: Mapped[str | None] = mapped_column(String(255))
    duns: Mapped[str | None] = mapped_column(String(255))
    ldapsupanncodeentite: Mapped[str | None] = mapped_column(String(255))
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("organization.id"))
    typeobj_id: Mapped[int | None] = mapped_column(ForeignKey("organizationtype.id"))

    parent: Mapped[Organization | None] = relationship(remote_side="Organization.id", viewonly=True)
    typeobj: Mapped[OrganizationType | None] = relationship(viewonly=True)


class Project(OscarBase):
    """An Oscar project: no parent and no status."""

    __tablename__ = "project"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str | None] = mapped_column(String(48))
    acronym: Mapped[str | None] = mapped_column(String(255))
    label: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    datecreated: Mapped[datetime | None] = mapped_column(OscarTimestamp)
    dateupdated: Mapped[datetime | None] = mapped_column(OscarTimestamp)

    disciplines: Mapped[list[Discipline]] = relationship(
        secondary="project_discipline", viewonly=True
    )


class Activity(_Trackable, OscarBase):
    """An Oscar activity. `numbers` is serialized PHP; the plugin decodes it."""

    __tablename__ = "activity"

    label: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    oscarnum: Mapped[str | None] = mapped_column(String(20))
    codeeotp: Mapped[str | None] = mapped_column(String(64))
    datestart: Mapped[date | None] = mapped_column(Date)
    dateend: Mapped[date | None] = mapped_column(Date)
    datesigned: Mapped[date | None] = mapped_column(Date)
    amount: Mapped[float | None] = mapped_column(Double)
    numbers: Mapped[str | None] = mapped_column(Text)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("project.id"))
    activitytype_id: Mapped[int | None] = mapped_column(ForeignKey("activitytype.id"))
    currency_id: Mapped[int | None] = mapped_column(ForeignKey("currency.id"))

    project: Mapped[Project | None] = relationship(viewonly=True)
    activitytype: Mapped[ActivityType | None] = relationship(viewonly=True)
    currency: Mapped[Currency | None] = relationship(viewonly=True)
    disciplines: Mapped[list[Discipline]] = relationship(
        secondary="activity_discipline", viewonly=True
    )


class ActivityPerson(_RoleLink, OscarBase):
    __tablename__ = "activityperson"

    person_id: Mapped[int | None] = mapped_column(ForeignKey("person.id"))
    activity_id: Mapped[int | None] = mapped_column(ForeignKey("activity.id"))
    roleobj_id: Mapped[int | None] = mapped_column(ForeignKey("user_role.id"))

    person: Mapped[Person | None] = relationship(viewonly=True)
    activity: Mapped[Activity | None] = relationship(viewonly=True)
    roleobj: Mapped[Role | None] = relationship(viewonly=True)


class ProjectMember(_RoleLink, OscarBase):
    __tablename__ = "projectmember"

    person_id: Mapped[int | None] = mapped_column(ForeignKey("person.id"))
    project_id: Mapped[int | None] = mapped_column(ForeignKey("project.id"))
    roleobj_id: Mapped[int | None] = mapped_column(ForeignKey("user_role.id"))

    person: Mapped[Person | None] = relationship(viewonly=True)
    project: Mapped[Project | None] = relationship(viewonly=True)
    roleobj: Mapped[Role | None] = relationship(viewonly=True)


class ActivityOrganization(_RoleLink, OscarBase):
    __tablename__ = "activityorganization"

    organization_id: Mapped[int | None] = mapped_column(ForeignKey("organization.id"))
    activity_id: Mapped[int | None] = mapped_column(ForeignKey("activity.id"))
    roleobj_id: Mapped[int | None] = mapped_column(ForeignKey("organizationrole.id"))

    organization: Mapped[Organization | None] = relationship(viewonly=True)
    activity: Mapped[Activity | None] = relationship(viewonly=True)
    roleobj: Mapped[OrganizationRole | None] = relationship(viewonly=True)


class ProjectPartner(_RoleLink, OscarBase):
    __tablename__ = "projectpartner"

    organization_id: Mapped[int | None] = mapped_column(ForeignKey("organization.id"))
    project_id: Mapped[int | None] = mapped_column(ForeignKey("project.id"))
    roleobj_id: Mapped[int | None] = mapped_column(ForeignKey("organizationrole.id"))

    organization: Mapped[Organization | None] = relationship(viewonly=True)
    project: Mapped[Project | None] = relationship(viewonly=True)
    roleobj: Mapped[OrganizationRole | None] = relationship(viewonly=True)


class ContractDocument(OscarBase):
    """One version of an attached file. `grant_id` is the activity; `dateupdoad` (sic) the upload.

    `path` is relative to `paths.document_oscar`; `location` is `local` or a URL.
    """

    __tablename__ = "contractdocument"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    grant_id: Mapped[int | None] = mapped_column(ForeignKey("activity.id"))
    typedocument_id: Mapped[int | None] = mapped_column(ForeignKey("typedocument.id"))
    path: Mapped[str] = mapped_column(String(255))
    filename: Mapped[str | None] = mapped_column(String(255))
    filetypemime: Mapped[str | None] = mapped_column(String(255))
    filesize: Mapped[int | None] = mapped_column(Integer)
    version: Mapped[int | None] = mapped_column(Integer)
    dateupdoad: Mapped[datetime | None] = mapped_column(OscarTimestamp)
    private: Mapped[bool | None] = mapped_column(Boolean)
    location: Mapped[str] = mapped_column(String(255))
    status: Mapped[int] = mapped_column(Integer)

    activity: Mapped[Activity | None] = relationship(viewonly=True)
    typedocument: Mapped[TypeDocument | None] = relationship(viewonly=True)


class WorkPackage(_Trackable, OscarBase):
    __tablename__ = "workpackage"

    activity_id: Mapped[int | None] = mapped_column(ForeignKey("activity.id"))
    code: Mapped[str] = mapped_column(String(255))
    label: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    datestart: Mapped[date | None] = mapped_column(Date)
    dateend: Mapped[date | None] = mapped_column(Date)

    activity: Mapped[Activity | None] = relationship(viewonly=True)


class WorkPackagePerson(_Trackable, OscarBase):
    __tablename__ = "workpackageperson"

    workpackage_id: Mapped[int | None] = mapped_column(ForeignKey("workpackage.id"))
    person_id: Mapped[int | None] = mapped_column(ForeignKey("person.id"))
    duration: Mapped[int] = mapped_column(Integer)

    workpackage: Mapped[WorkPackage | None] = relationship(viewonly=True)
    person: Mapped[Person | None] = relationship(viewonly=True)

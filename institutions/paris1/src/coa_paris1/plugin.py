"""`Paris1Plugin`: Paris 1's Oscar scope as target records.

Scope (AD-29): an activity is in scope when its project is set, its type is one of the root
types or a descendant of one, and its status is one of the 14 mapped statuses. Work packages,
participations and organisation roles hang off the in-scope activities; persons and
organisations are the closure of what those reference (AD-32).
"""

from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any

import structlog
from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import QueryableAttribute, Session, defer, selectinload

from coa.oscar import (
    Activity,
    ActivityOrganization,
    ActivityPerson,
    ActivityType,
    ContractDocument,
    Discipline,
    Organization,
    OscarBase,
    Person,
    Project,
    WorkPackage,
    WorkPackagePerson,
)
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
    FundingIdentifierType,
    OrganisationIdentifierType,
    ParticipationRole,
    PersonIdentifierType,
    ProjectKind,
    SubjectScheme,
)
from coa_paris1.mapping import (
    CURRENCIES,
    EXCLUDED_STATUSES,
    FUNDING_DATE_STATUSES,
    ORGANISATION_IDENTIFIERS,
    ORGANISATION_ROLES,
    PERSON_ROLES,
    PROJECT_STATUS_ORDER,
    ROLE_PRIORITY,
    STATUSES,
    organisation_code_type,
    split_discipline,
)

__all__ = ["Paris1Plugin", "RootActivityTypeError"]

_CENT = Decimal("0.01")
_DELETED_DOCUMENT = 5
"""`contractdocument.status` of a deleted version (`AbstractVersionnedDocument`)."""
_DELETED_LINK = 0
"""`TraitTrackable.status` of a legacy deleted row (AD-37)."""
_BATCH = 5000
"""Ids per `IN` list, well under PostgreSQL's bind parameter limit."""

log = structlog.get_logger("coa_paris1")


class RootActivityTypeError(LookupError):
    """A root activity type label matches no `activitytype` row, or several."""

    def __init__(self, label: str, matches: int) -> None:
        super().__init__(
            f"root activity type {label!r} matches {matches} activitytype rows, expected 1"
        )
        self.label = label
        self.matches = matches


def _key(entity: str, oscar_id: int) -> str:
    return f"oscar:{entity}:{oscar_id}"


class Paris1Plugin:
    """Maps the in-scope activities of Paris 1's Oscar (E03-REQ-02 to -22)."""

    def __init__(self, root_activity_types: Sequence[str]) -> None:
        self.root_activity_types = tuple(root_activity_types)

    def transform(self, session: Session) -> TargetSnapshot:
        activities = self._in_scope(session)
        work_packages = _work_packages(session, activities)
        person_links = _person_links(session, activities)
        participations = [
            *_merged_participations(person_links),
            *_requester_participations(person_links),
            *_work_package_participations(session, work_packages, person_links),
        ]
        organisation_roles = _organisation_roles(session, activities)
        return TargetSnapshot(
            organisations=_sorted(
                _organisations(session, {r.organisation_key for r in organisation_roles})
            ),
            persons=_sorted(_persons(session, {p.person_key for p in participations})),
            projects=_sorted([*self._projects(activities), *(wp.record for wp in work_packages)]),
            fundings=_sorted(self._fundings(activities)),
            participations=_sorted(participations),
            organisation_roles=_sorted(organisation_roles),
            file_versions=_sorted(self._file_versions(session, activities)),
        )

    def _subtree(self, session: Session) -> list[int]:
        """Ids of the root types and their descendants (nested set, roots included).

        Each id comes once, nested roots included (E05-REQ-14).
        """
        roots: list[ActivityType] = []
        for label in self.root_activity_types:
            matches = session.scalars(select(ActivityType).where(ActivityType.label == label)).all()
            if len(matches) != 1:
                raise RootActivityTypeError(label, len(matches))
            roots.extend(matches)
        return list(
            session.scalars(
                select(ActivityType.id).where(
                    or_(
                        *(
                            and_(ActivityType.lft >= root.lft, ActivityType.rgt <= root.rgt)
                            for root in roots
                        )
                    )
                )
            )
        )

    def _in_scope(self, session: Session) -> list[Activity]:
        """In-scope activities by id; logs the count of each unmapped, non-excluded status and
        of each activity type left out."""
        subtree = self._subtree(session)
        candidates = session.scalars(
            select(Activity)
            .where(
                Activity.project_id.is_not(None),
                Activity.activitytype_id.in_(subtree),
            )
            .options(
                selectinload(Activity.project).selectinload(Project.disciplines),
                selectinload(Activity.disciplines),
                selectinload(Activity.currency),
                defer(Activity.numbers),
            )
            .order_by(Activity.id)
        ).all()
        left_out = Counter(
            a.status
            for a in candidates
            if a.status not in STATUSES and a.status not in EXCLUDED_STATUSES
        )
        for status, count in sorted(left_out.items(), key=lambda item: (item[0] is None, item)):
            log.info(
                "activities out of scope",
                status="null" if status is None else status,
                count=count,
            )
        _log_type_exclusions(session, subtree)
        return [a for a in candidates if a.status in STATUSES]

    def _projects(self, activities: Sequence[Activity]) -> list[ProjectRecord]:
        by_project: defaultdict[int, list[Activity]] = defaultdict(list)
        for a in activities:
            assert a.project_id is not None
            by_project[a.project_id].append(a)
        records = []
        for project_id, project_activities in by_project.items():
            project = project_activities[0].project
            assert project is not None
            codes = [a.status for a in project_activities if a.status is not None]
            best = min((STATUSES[c].project for c in codes), key=PROJECT_STATUS_ORDER.index)
            label_code = min(c for c in codes if STATUSES[c].project == best)
            starts = [a.datestart for a in project_activities if a.datestart is not None]
            ends = [a.dateend for a in project_activities if a.dateend is not None]
            acronym = (project.acronym or "").strip() or None
            records.append(
                ProjectRecord(
                    source_key=_key("project", project_id),
                    kind=ProjectKind.PROJECT,
                    name=project.label,
                    code=project.code,
                    acronym=acronym,
                    description=project.description,
                    status=best,
                    source_status_label=STATUSES[label_code].label,
                    start_date=min(starts, default=None),
                    end_date=max(ends, default=None),
                    subjects=_subjects(
                        [project.disciplines, *(a.disciplines for a in project_activities)]
                    ),
                )
            )
        return records

    def _fundings(self, activities: Sequence[Activity]) -> list[FundingRecord]:
        unmapped: Counter[str] = Counter()
        records = []
        for a in activities:
            assert a.project_id is not None and a.status is not None
            status = STATUSES[a.status]
            currency = None
            if a.currency is not None:
                currency = CURRENCIES.get(a.currency.label)
                if currency is None:
                    unmapped[a.currency.label] += 1
            amount = None
            if a.amount is not None and currency is not None:
                amount = Decimal(str(a.amount)).quantize(_CENT, ROUND_HALF_EVEN)
            keeps_dates = a.status in FUNDING_DATE_STATUSES
            oscarnum = (a.oscarnum or "").strip()
            records.append(
                FundingRecord(
                    source_key=_key("activity", a.id),
                    project_key=_key("project", a.project_id),
                    name=a.label,
                    status=status.funding,
                    source_status_label=status.label,
                    start_date=a.datestart if keeps_dates else None,
                    end_date=a.dateend if keeps_dates else None,
                    amount=amount,
                    currency=currency,
                    identifiers=(
                        (Identifier(type=FundingIdentifierType.LOCAL, value=oscarnum),)
                        if oscarnum
                        else ()
                    ),
                )
            )
        for label, count in sorted(unmapped.items()):
            log.warning("unmapped currency", label=label, count=count)
        return records

    def _file_versions(
        self, session: Session, activities: Sequence[Activity]
    ) -> list[FileVersionRecord]:
        """Local, not deleted versions of in-scope activities, every type (AD-34)."""
        documents = session.scalars(
            select(ContractDocument)
            .where(
                ContractDocument.grant_id.in_([a.id for a in activities]),
                ContractDocument.location == "local",
                ContractDocument.status != _DELETED_DOCUMENT,
            )
            .options(selectinload(ContractDocument.typedocument))
            .order_by(ContractDocument.id)
        )
        records = []
        for d in documents:
            assert d.grant_id is not None
            records.append(
                FileVersionRecord(
                    source_key=_key("contractdocument", d.id),
                    funding_key=_key("activity", d.grant_id),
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
                    source_document_type_label=(
                        d.typedocument.label if d.typedocument is not None else None
                    ),
                )
            )
        return records


def _log_type_exclusions(session: Session, subtree: Sequence[int]) -> None:
    """Log, per type label, the count of activities only their type leaves out: project set and
    status mapped (E05-REQ-21, -22). No type is logged as `null`."""
    rows = session.execute(
        select(ActivityType.label, func.count(Activity.id))
        .select_from(Activity)
        .outerjoin(ActivityType, Activity.activitytype_id == ActivityType.id)
        .where(
            Activity.project_id.is_not(None),
            Activity.status.in_(STATUSES),
            or_(Activity.activitytype_id.is_(None), Activity.activitytype_id.not_in(subtree)),
        )
        .group_by(ActivityType.label)
    ).all()
    for label, count in sorted(rows, key=lambda row: (row[0] is None, row[0] or "")):
        log.info(
            "activities out of root types",
            activity_type="null" if label is None else label,
            count=count,
        )


@dataclass(frozen=True)
class _PersonLink:
    """A live, mapped `activityperson` link of an in-scope activity."""

    project_id: int
    activity_id: int
    person_id: int
    role: ParticipationRole
    role_label: str
    start: datetime | None
    end: datetime | None


@dataclass(frozen=True)
class _WorkPackage:
    """A returned work package and the in-scope activity it belongs to."""

    id: int
    activity_id: int
    record: ProjectRecord


type _Link = ActivityPerson | ActivityOrganization | WorkPackage | WorkPackagePerson
"""Oscar rows with a `TraitTrackable` status that AD-37 filters."""


def _live[M: _Link](entity: type[M], *required: QueryableAttribute[Any]) -> Select[M]:
    """Rows of `entity` not legacy deleted and with every `required` column set (AD-37).

    A null `status` stays.
    """
    return select(entity).where(
        or_(entity.status.is_(None), entity.status != _DELETED_LINK),
        *(column.is_not(None) for column in required),
    )


def _batches(ids: Iterable[int]) -> Iterator[list[int]]:
    ordered = sorted(set(ids))
    for start in range(0, len(ordered), _BATCH):
        yield ordered[start : start + _BATCH]


def _where_in[M: OscarBase](
    session: Session,
    statement: Select[M],
    column: QueryableAttribute[Any],
    ids: Iterable[int],
) -> list[M]:
    """Run `statement` restricted to `column IN ids`, in batches; rows in no set order."""
    rows: list[M] = []
    for batch in _batches(ids):
        rows.extend(session.scalars(statement.where(column.in_(batch))))
    return rows


def _day(moment: datetime | None) -> date | None:
    """Calendar day of an `OscarTimestamp`, already in `COA_OSCAR_TIMEZONE`."""
    return None if moment is None else moment.date()


def _work_packages(session: Session, activities: Sequence[Activity]) -> list[_WorkPackage]:
    """Live work packages of in-scope activities, under the activity's project (E03-REQ-12)."""
    projects = {a.id: a.project_id for a in activities}
    rows = _where_in(
        session,
        _live(WorkPackage, WorkPackage.activity_id),
        WorkPackage.activity_id,
        projects,
    )
    packages = []
    for wp in rows:
        assert wp.activity_id is not None
        project_id = projects[wp.activity_id]
        assert project_id is not None
        packages.append(
            _WorkPackage(
                id=wp.id,
                activity_id=wp.activity_id,
                record=ProjectRecord(
                    source_key=_key("workpackage", wp.id),
                    kind=ProjectKind.WORK_PACKAGE,
                    parent_key=_key("project", project_id),
                    code=wp.code,
                    name=wp.label,
                    description=wp.description,
                    start_date=wp.datestart,
                    end_date=wp.dateend,
                ),
            )
        )
    return packages


def _person_links(session: Session, activities: Sequence[Activity]) -> list[_PersonLink]:
    """Live `activityperson` links of in-scope activities with a mapped role (E03-REQ-13)."""
    projects = {a.id: a.project_id for a in activities}
    rows = _where_in(
        session,
        _live(
            ActivityPerson,
            ActivityPerson.person_id,
            ActivityPerson.activity_id,
            ActivityPerson.roleobj_id,
        ).options(selectinload(ActivityPerson.roleobj)),
        ActivityPerson.activity_id,
        projects,
    )
    links = []
    for row in rows:
        assert row.activity_id is not None and row.person_id is not None
        assert row.roleobj is not None
        project_id = projects[row.activity_id]
        role = PERSON_ROLES.get(row.roleobj.role_id)
        if role is None or project_id is None:
            continue
        links.append(
            _PersonLink(
                project_id=project_id,
                activity_id=row.activity_id,
                person_id=row.person_id,
                role=role,
                role_label=row.roleobj.role_id,
                start=row.datestart,
                end=row.dateend,
            )
        )
    return links


def _merged_participations(links: Sequence[_PersonLink]) -> list[ParticipationRecord]:
    """One participation per project, person and mapped role, from activity links only
    (AD-30, AD-31, AD-50, E03-REQ-14, E05-REQ-09)."""
    groups: defaultdict[tuple[int, int, ParticipationRole], list[_PersonLink]] = defaultdict(list)
    for link in links:
        groups[(link.project_id, link.person_id, link.role)].append(link)
    records = []
    for (project_id, person_id, role), group in groups.items():
        starts = [_day(link.start) for link in group]
        ends = [_day(link.end) for link in group]
        records.append(
            ParticipationRecord(
                source_key=f"oscar:participation:{project_id}:{person_id}:{role.value}",
                project_key=_key("project", project_id),
                person_key=_key("person", person_id),
                role=role,
                source_role_label=group[0].role_label,
                start_date=None if None in starts else min(d for d in starts if d is not None),
                end_date=None if None in ends else max(d for d in ends if d is not None),
            )
        )
    return records


def _requester_participations(links: Sequence[_PersonLink]) -> list[ParticipationRecord]:
    """One `requester` participation per activity and principal investigator, on the
    activity's funding, with no dates or hours (AD-49, E05-REQ-06, -07)."""
    first: dict[tuple[int, int], _PersonLink] = {}
    for link in links:
        if link.role is ParticipationRole.PRINCIPAL_INVESTIGATOR:
            first.setdefault((link.activity_id, link.person_id), link)
    return [
        ParticipationRecord(
            source_key=(
                f"oscar:participation:{link.project_id}:{link.person_id}"
                f":{ParticipationRole.REQUESTER.value}:{link.activity_id}"
            ),
            project_key=_key("project", link.project_id),
            person_key=_key("person", link.person_id),
            role=ParticipationRole.REQUESTER,
            funding_key=_key("activity", link.activity_id),
            source_role_label=link.role_label,
        )
        for link in first.values()
    ]


def _work_package_participations(
    session: Session, work_packages: Sequence[_WorkPackage], activity_links: Sequence[_PersonLink]
) -> list[ParticipationRecord]:
    """One participation per live `workpackageperson` whose person has a mapped role on the
    work package's activity (E03-REQ-15, AD-31)."""
    roles: defaultdict[tuple[int, int], dict[ParticipationRole, str]] = defaultdict(dict)
    for link in activity_links:
        roles[(link.activity_id, link.person_id)][link.role] = link.role_label
    packages = {wp.id: wp for wp in work_packages}
    rows = _where_in(
        session,
        _live(WorkPackagePerson, WorkPackagePerson.workpackage_id, WorkPackagePerson.person_id),
        WorkPackagePerson.workpackage_id,
        packages,
    )
    records = []
    for row in rows:
        assert row.workpackage_id is not None and row.person_id is not None
        wp = packages[row.workpackage_id]
        held = roles.get((wp.activity_id, row.person_id), {})
        role = next((r for r in ROLE_PRIORITY if r in held), None)
        if role is None:
            continue
        records.append(
            ParticipationRecord(
                source_key=_key("workpackageperson", row.id),
                project_key=wp.record.source_key,
                person_key=_key("person", row.person_id),
                role=role,
                source_role_label=held[role],
                planned_hours=Decimal(row.duration).quantize(_CENT),
            )
        )
    return records


def _organisation_roles(
    session: Session, activities: Sequence[Activity]
) -> list[OrganisationRoleRecord]:
    """Live `activityorganization` links with a mapped role (E03-REQ-17, -18)."""
    projects = {a.id: a.project_id for a in activities}
    rows = _where_in(
        session,
        _live(
            ActivityOrganization,
            ActivityOrganization.organization_id,
            ActivityOrganization.activity_id,
            ActivityOrganization.roleobj_id,
        ).options(selectinload(ActivityOrganization.roleobj)),
        ActivityOrganization.activity_id,
        projects,
    )
    records = []
    for row in rows:
        assert row.activity_id is not None and row.organization_id is not None
        assert row.roleobj is not None
        project_id = projects[row.activity_id]
        role = ORGANISATION_ROLES.get(row.roleobj.label)
        if role is None or project_id is None:
            continue
        records.append(
            OrganisationRoleRecord(
                source_key=_key("activityorganization", row.id),
                project_key=_key("project", project_id),
                organisation_key=_key("organization", row.organization_id),
                role=role,
                funding_key=_key("activity", row.activity_id),
                source_role_label=row.roleobj.label,
                start_date=_day(row.datestart),
                end_date=_day(row.dateend),
            )
        )
    return records


def _oscar_id(key: str) -> int:
    return int(key.rsplit(":", 1)[1])


def _persons(session: Session, keys: Iterable[str]) -> list[PersonRecord]:
    """One person per person a returned participation references (E03-REQ-16, AD-32)."""
    rows = _where_in(session, select(Person), Person.id, (_oscar_id(k) for k in keys))
    records = []
    for p in rows:
        login = (p.ladaplogin or "").strip()
        records.append(
            PersonRecord(
                source_key=_key("person", p.id),
                given_name=p.firstname,
                family_name=p.lastname,
                identifiers=(
                    (Identifier(type=PersonIdentifierType.LOCAL, value=login),) if login else ()
                ),
            )
        )
    return records


def _organisations(session: Session, keys: Iterable[str]) -> list[OrganisationRecord]:
    """Referenced organisations and all their ancestors, parent cycles broken (E03-REQ-19,
    AD-32)."""
    statement = select(Organization).options(selectinload(Organization.typeobj))
    found: dict[int, Organization] = {}
    pending = {_oscar_id(k) for k in keys}
    while pending:
        loaded = _where_in(session, statement, Organization.id, pending)
        found.update((o.id, o) for o in loaded)
        pending = {
            o.parent_id for o in loaded if o.parent_id is not None and o.parent_id not in found
        }
    parents = _break_cycles({o.id: o.parent_id for o in found.values()})
    records = []
    for o in found.values():
        parent_id = parents[o.id]
        identifiers: list[Identifier[OrganisationIdentifierType]] = []
        for column, kind in ORGANISATION_IDENTIFIERS.items():
            value = (getattr(o, column) or "").strip()
            if value:
                identifier = Identifier[OrganisationIdentifierType](
                    type=kind or organisation_code_type(value), value=value
                )
                if identifier not in identifiers:
                    identifiers.append(identifier)
        records.append(
            OrganisationRecord(
                source_key=_key("organization", o.id),
                parent_key=None if parent_id is None else _key("organization", parent_id),
                name=o.fullname or o.shortname,
                short_name=o.shortname,
                type_label=o.typeobj.label if o.typeobj is not None else None,
                country_code=(o.codepays or "").strip().upper() or None,
                city=o.city,
                url=o.url,
                identifiers=tuple(identifiers),
            )
        )
    return records


def _break_cycles(parents: dict[int, int | None]) -> dict[int, int | None]:
    """Null the parent of the lowest id on each parent cycle, and log its key (AD-32)."""
    parents = dict(parents)
    done: set[int] = set()
    for start in sorted(parents):
        path: list[int] = []
        on_path: set[int] = set()
        node: int | None = start
        while node is not None and node not in done and node not in on_path:
            path.append(node)
            on_path.add(node)
            node = parents.get(node)
        if node is not None and node in on_path:
            lowest = min(path[path.index(node) :])
            parents[lowest] = None
            log.warning("organisation parent cycle broken", source_key=_key("organization", lowest))
        done.update(path)
    return parents


def _subjects(discipline_lists: Iterable[Iterable[Discipline]]) -> tuple[Subject, ...]:
    """One `erc` subject per distinct discipline, sorted by (code, label) (AD-36)."""
    distinct = {d.id: d for disciplines in discipline_lists for d in disciplines}
    subjects = []
    for discipline in distinct.values():
        code, label = split_discipline(discipline.label)
        subjects.append(Subject(scheme=SubjectScheme.ERC, code=code, label=label))
    return tuple(sorted(subjects, key=lambda s: (s.code or "", s.label)))


def _sorted[
    R: OrganisationRecord
    | PersonRecord
    | ProjectRecord
    | FundingRecord
    | ParticipationRecord
    | OrganisationRoleRecord
    | FileVersionRecord
](
    records: Iterable[R],
) -> tuple[R, ...]:
    return tuple(sorted(records, key=lambda r: r.source_key))

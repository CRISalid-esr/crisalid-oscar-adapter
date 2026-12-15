"""`Paris1Plugin`: Paris 1's Oscar scope as projects, fundings and file versions.

Scope (AD-29): an activity is in scope when its project is set, its type is the root type or
one of its descendants, and its status is one of the 14 mapped statuses.
"""

from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from decimal import ROUND_HALF_EVEN, Decimal

import structlog
from sqlalchemy import select
from sqlalchemy.orm import Session, defer, selectinload

from coa.oscar import Activity, ActivityType, ContractDocument, Discipline, Project
from coa.plugins import TargetSnapshot
from coa.target.records import (
    FileVersionRecord,
    FundingRecord,
    Identifier,
    ProjectRecord,
    Subject,
)
from coa.target.vocab import FundingIdentifierType, ProjectKind, SubjectScheme
from coa_paris1.mapping import (
    CURRENCIES,
    EXCLUDED_STATUSES,
    FUNDING_DATE_STATUSES,
    PROJECT_STATUS_ORDER,
    STATUSES,
    split_discipline,
)

__all__ = ["Paris1Plugin", "RootActivityTypeError"]

_CENT = Decimal("0.01")
_DELETED_DOCUMENT = 5
"""`contractdocument.status` of a deleted version (`AbstractVersionnedDocument`)."""

log = structlog.get_logger("coa_paris1")


class RootActivityTypeError(LookupError):
    """The root activity type label matches no `activitytype` row, or several."""

    def __init__(self, label: str, matches: int) -> None:
        super().__init__(
            f"root activity type {label!r} matches {matches} activitytype rows, expected 1"
        )
        self.label = label
        self.matches = matches


def _key(entity: str, oscar_id: int) -> str:
    return f"oscar:{entity}:{oscar_id}"


class Paris1Plugin:
    """Maps the in-scope activities of Paris 1's Oscar (E03-REQ-02 to -11, -20 to -22)."""

    def __init__(self, root_activity_type: str) -> None:
        self.root_activity_type = root_activity_type

    def transform(self, session: Session) -> TargetSnapshot:
        activities = self._in_scope(session)
        return TargetSnapshot(
            projects=_sorted(self._projects(activities)),
            fundings=_sorted(self._fundings(activities)),
            file_versions=_sorted(self._file_versions(session, activities)),
        )

    def _subtree(self, session: Session) -> list[int]:
        """Ids of the root type and its descendants (nested set, root included)."""
        roots = session.scalars(
            select(ActivityType).where(ActivityType.label == self.root_activity_type)
        ).all()
        if len(roots) != 1:
            raise RootActivityTypeError(self.root_activity_type, len(roots))
        (root,) = roots
        return list(
            session.scalars(
                select(ActivityType.id).where(
                    ActivityType.lft >= root.lft, ActivityType.rgt <= root.rgt
                )
            )
        )

    def _in_scope(self, session: Session) -> list[Activity]:
        """In-scope activities by id; logs the count of each unmapped, non-excluded status."""
        candidates = session.scalars(
            select(Activity)
            .where(
                Activity.project_id.is_not(None),
                Activity.activitytype_id.in_(self._subtree(session)),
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


def _subjects(discipline_lists: Iterable[Iterable[Discipline]]) -> tuple[Subject, ...]:
    """One `erc` subject per distinct discipline, sorted by (code, label) (AD-36)."""
    distinct = {d.id: d for disciplines in discipline_lists for d in disciplines}
    subjects = []
    for discipline in distinct.values():
        code, label = split_discipline(discipline.label)
        subjects.append(Subject(scheme=SubjectScheme.ERC, code=code, label=label))
    return tuple(sorted(subjects, key=lambda s: (s.code or "", s.label)))


def _sorted[R: ProjectRecord | FundingRecord | FileVersionRecord](
    records: Iterable[R],
) -> tuple[R, ...]:
    return tuple(sorted(records, key=lambda r: r.source_key))

"""Snapshot checks, refresh plan and phased writes (AD-19, AD-21).

In this version every planned record is a creation into an empty target: updates, soft
deletions, restorations and the delete guard come with story 2.2.
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any, Protocol

from pydantic import BaseModel
from sqlalchemy import Connection, Engine, Table

from coa.plugins import TargetSnapshot
from coa.sync.canonical import canonical_form, fingerprint_of_form
from coa.target.records import OrganisationRoleRecord, ParticipationRecord
from coa.target.tables import (
    TARGET_TABLES,
    file_version,
    funding,
    organisation,
    organisation_role,
    participation,
    person,
    project,
)

__all__ = [
    "InvalidSnapshotError",
    "RefreshCounts",
    "RefreshPlan",
    "TableCounts",
    "apply_plan",
    "plan_refresh",
]


class InvalidSnapshotError(ValueError):
    """The snapshot breaks an AD-21 rule; nothing is written."""


@dataclass(frozen=True)
class TableCounts:
    created: int = 0
    updated: int = 0
    deleted: int = 0
    restored: int = 0


RefreshCounts = dict[str, TableCounts]
"""Counts per target table name."""

_FIELD_TABLES: Mapping[str, Table] = {
    "organisations": organisation,
    "persons": person,
    "projects": project,
    "fundings": funding,
    "participations": participation,
    "organisation_roles": organisation_role,
    "file_versions": file_version,
}
"""Snapshot field to target table."""

_REFERENCES: tuple[tuple[str, str, str], ...] = (
    ("organisations", "parent_key", "organisations"),
    ("projects", "parent_key", "projects"),
    ("fundings", "project_key", "projects"),
    ("participations", "project_key", "projects"),
    ("participations", "funding_key", "fundings"),
    ("participations", "person_key", "persons"),
    ("organisation_roles", "project_key", "projects"),
    ("organisation_roles", "funding_key", "fundings"),
    ("organisation_roles", "organisation_key", "organisations"),
    ("file_versions", "funding_key", "fundings"),
)
"""(snapshot field, reference attribute, referenced snapshot field)."""

_TREE_TABLES: tuple[Table, ...] = (project, funding, participation, organisation_role, file_version)
"""Tables of a project tree transaction (AD-19), in dependency order."""

type _Rows = tuple[dict[str, Any], ...]


@dataclass(frozen=True)
class _Transaction:
    """Rows written in one transaction, per table in dependency order."""

    label: str
    inserts: tuple[tuple[Table, _Rows], ...]

    @property
    def empty(self) -> bool:
        return not any(rows for _, rows in self.inserts)


@dataclass(frozen=True)
class RefreshPlan:
    """What `apply_plan` writes. Only `planned` is public."""

    planned: RefreshCounts
    _entities: _Transaction = field(repr=False)
    _trees: tuple[_Transaction, ...] = field(repr=False)


class _Keyed(Protocol):
    @property
    def source_key(self) -> str: ...


def _records(snapshot: TargetSnapshot, name: str) -> tuple[_Keyed, ...]:
    records: tuple[_Keyed, ...] = getattr(snapshot, name)
    return records


def _check_unique(snapshot: TargetSnapshot) -> None:
    for name, table in _FIELD_TABLES.items():
        seen: set[str] = set()
        for record in _records(snapshot, name):
            key = record.source_key
            if key in seen:
                raise InvalidSnapshotError(f"duplicate source_key {key!r} in {table.name}")
            seen.add(key)


def _check_references(snapshot: TargetSnapshot) -> None:
    keys = {name: {r.source_key for r in _records(snapshot, name)} for name in _FIELD_TABLES}
    for name, attribute, target in _REFERENCES:
        for record in _records(snapshot, name):
            value: str | None = getattr(record, attribute)
            if value is not None and value not in keys[target]:
                raise InvalidSnapshotError(
                    f"{_FIELD_TABLES[name].name} {record.source_key!r}: "
                    f"{attribute} {value!r} names no {_FIELD_TABLES[target].name} in the snapshot"
                )


def _roots(parents: Mapping[str, str | None], table: str) -> dict[str, str]:
    """Root of each key through its `parent_key` chain; rejects cycles."""
    roots: dict[str, str] = {}
    for start in parents:
        path: list[str] = []
        on_path: set[str] = set()
        key = start
        while key not in roots:
            if key in on_path:
                raise InvalidSnapshotError(f"cycle in {table}.parent_key through {key!r}")
            path.append(key)
            on_path.add(key)
            parent = parents[key]
            if parent is None:
                roots[key] = key
                break
            key = parent
        root = roots[key]
        for visited in path:
            roots[visited] = root
    return roots


def _check_cross_tree(
    rows: Iterable[ParticipationRecord | OrganisationRoleRecord],
    table: str,
    project_root: Mapping[str, str],
    funding_root: Mapping[str, str],
) -> None:
    for row in rows:
        if row.funding_key is None:
            continue
        if funding_root[row.funding_key] != project_root[row.project_key]:
            raise InvalidSnapshotError(
                f"{table} {row.source_key!r}: funding {row.funding_key!r} is in another "
                f"project tree than project {row.project_key!r}"
            )


def _row(record: BaseModel, source_system: str) -> dict[str, Any]:
    form = canonical_form(record)
    return form | {"source_system": source_system, "fingerprint": fingerprint_of_form(form)}


def _rows(records: Iterable[BaseModel], source_system: str) -> _Rows:
    return tuple(_row(record, source_system) for record in records)


def plan_refresh(
    snapshot: TargetSnapshot,
    conn: Connection,
    source_system: str,
    max_delete_ratio: float,
) -> RefreshPlan:
    """Check `snapshot` (AD-21) and plan its writes. Writes nothing.

    Raises `InvalidSnapshotError` on a duplicate `source_key` within a type, a `*_key` that
    names no record of the referenced type, a `parent_key` cycle, or a `funding_key` whose
    funding is in another project tree than the row's project. `conn` and
    `max_delete_ratio` serve the comparison with stored rows and the delete guard (story 2.2);
    here every record is planned as a creation.
    """
    del conn, max_delete_ratio  # used from story 2.2
    _check_unique(snapshot)
    _check_references(snapshot)
    _roots({o.source_key: o.parent_key for o in snapshot.organisations}, organisation.name)
    project_root = _roots({p.source_key: p.parent_key for p in snapshot.projects}, project.name)
    funding_root = {f.source_key: project_root[f.project_key] for f in snapshot.fundings}
    _check_cross_tree(snapshot.participations, participation.name, project_root, funding_root)
    _check_cross_tree(
        snapshot.organisation_roles, organisation_role.name, project_root, funding_root
    )

    entities = _Transaction(
        label="organisations and persons",
        inserts=(
            (organisation, _rows(snapshot.organisations, source_system)),
            (person, _rows(snapshot.persons, source_system)),
        ),
    )

    by_tree: dict[str, dict[Table, list[BaseModel]]] = {
        root: {table: [] for table in _TREE_TABLES} for root in sorted(set(project_root.values()))
    }
    for p in snapshot.projects:
        by_tree[project_root[p.source_key]][project].append(p)
    for f in snapshot.fundings:
        by_tree[funding_root[f.source_key]][funding].append(f)
    for r in snapshot.participations:
        by_tree[project_root[r.project_key]][participation].append(r)
    for o in snapshot.organisation_roles:
        by_tree[project_root[o.project_key]][organisation_role].append(o)
    for v in snapshot.file_versions:
        by_tree[funding_root[v.funding_key]][file_version].append(v)
    trees = tuple(
        _Transaction(
            label=f"project tree {root}",
            inserts=tuple(
                (table, _rows(records, source_system)) for table, records in tables.items()
            ),
        )
        for root, tables in by_tree.items()
    )

    planned = {
        table.name: TableCounts(created=len(_records(snapshot, name)))
        for name, table in _FIELD_TABLES.items()
    }
    return RefreshPlan(planned=planned, _entities=entities, _trees=trees)


def apply_plan(
    plan: RefreshPlan,
    engine: Engine,
    on_progress: Callable[[RefreshCounts], None],
) -> RefreshCounts:
    """Write `plan` in the AD-19 phases and return the applied counts.

    Phase 1 writes organisations and persons in one transaction. Phase 2 writes each project
    tree in its own transaction, in `source_key` order of the root project. A transaction
    with nothing to write is not opened. `on_progress` receives the applied counts after
    each commit. IF a transaction fails, THEN it rolls back, no later transaction runs, and
    the error propagates.
    """
    applied: RefreshCounts = {table.name: TableCounts() for table in TARGET_TABLES}
    for transaction in (plan._entities, *plan._trees):
        if transaction.empty:
            continue
        with engine.begin() as conn:
            for table, rows in transaction.inserts:
                if rows:
                    conn.execute(table.insert(), list(rows))
        for table, rows in transaction.inserts:
            counts = applied[table.name]
            applied[table.name] = replace(counts, created=counts.created + len(rows))
        on_progress(dict(applied))
    return applied

"""Snapshot checks, comparison with stored rows, delete guard and phased writes.

`plan_refresh` checks the snapshot (AD-21), reads the stored keys, fingerprints and
`deleted_at` of one `source_system` (INV-8), classifies each record as created, updated,
restored, unchanged or deleted (E02-REQ-12 to -14), and runs the per-table delete guard.
`apply_plan` writes in three phases (AD-19): organisations and persons, each project tree,
then all soft deletions (INV-7).
"""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from pydantic import BaseModel
from sqlalchemy import Connection, Engine, Table, Text, any_, bindparam, func, select
from sqlalchemy.dialects.postgresql import ARRAY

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
    "DeleteGuardError",
    "InvalidSnapshotError",
    "RefreshCounts",
    "RefreshPlan",
    "TableCounts",
    "apply_plan",
    "plan_refresh",
]


class InvalidSnapshotError(ValueError):
    """The snapshot breaks an AD-21 rule; nothing is written."""


class DeleteGuardError(ValueError):
    """A table's planned deletions exceed `COA_MAX_DELETE_RATIO` (AD-21); nothing is written.

    `ratios` holds, for every table with live rows, its planned deletions / live rows.
    """

    def __init__(self, message: str, ratios: dict[str, float]) -> None:
        super().__init__(message)
        self.ratios = ratios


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

_IDENTITY = ("source_system", "source_key")


@dataclass(frozen=True)
class _Writes:
    """Writes to one table: created, updated and restored rows; source keys to soft-delete."""

    table: Table
    created: _Rows = ()
    updated: _Rows = ()
    restored: _Rows = ()
    deleted: tuple[str, ...] = ()

    @property
    def empty(self) -> bool:
        return not (self.created or self.updated or self.restored or self.deleted)

    @property
    def counts(self) -> TableCounts:
        return TableCounts(
            created=len(self.created),
            updated=len(self.updated),
            deleted=len(self.deleted),
            restored=len(self.restored),
        )


@dataclass(frozen=True)
class _Transaction:
    """Writes of one transaction, per table in the order they run."""

    label: str
    writes: tuple[_Writes, ...]

    @property
    def empty(self) -> bool:
        return all(w.empty for w in self.writes)


@dataclass(frozen=True)
class RefreshPlan:
    """What `apply_plan` writes. Only `planned` is public."""

    planned: RefreshCounts
    _source_system: str = field(repr=False)
    _entities: _Transaction = field(repr=False)
    _trees: tuple[_Transaction, ...] = field(repr=False)
    _deletions: _Transaction = field(repr=False)


@dataclass(frozen=True)
class _Stored:
    """Stored rows of one table for `COA_SOURCE_SYSTEM`: fingerprint and soft-delete state."""

    fingerprints: dict[str, str]
    deleted: frozenset[str]

    @property
    def live(self) -> frozenset[str]:
        return frozenset(self.fingerprints) - self.deleted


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


def _read_stored(conn: Connection, table: Table, source_system: str) -> _Stored:
    """Keys, fingerprints and soft-delete state of `table` rows of `source_system` (INV-8)."""
    result = conn.execute(
        select(
            table.c.source_key,
            table.c.fingerprint,
            table.c.deleted_at.is_not(None).label("deleted"),
        ).where(table.c.source_system == source_system)
    )
    fingerprints: dict[str, str] = {}
    deleted: set[str] = set()
    for key, stored_fingerprint, is_deleted in result:
        fingerprints[key] = stored_fingerprint
        if is_deleted:
            deleted.add(key)
    return _Stored(fingerprints=fingerprints, deleted=frozenset(deleted))


def _classify(table: Table, rows: _Rows, stored: _Stored) -> _Writes:
    """Created, updated and restored rows of `rows` against `stored` (E02-REQ-12 to -14).

    A restored row is always written, even with an unchanged fingerprint. Unchanged live rows
    are left out.
    """
    created: list[dict[str, Any]] = []
    updated: list[dict[str, Any]] = []
    restored: list[dict[str, Any]] = []
    for row in rows:
        key = row["source_key"]
        if key not in stored.fingerprints:
            created.append(row)
        elif key in stored.deleted:
            restored.append(row)
        elif stored.fingerprints[key] != row["fingerprint"]:
            updated.append(row)
    return _Writes(
        table=table, created=tuple(created), updated=tuple(updated), restored=tuple(restored)
    )


def _check_delete_guard(
    deletions: Mapping[str, int], live: Mapping[str, int], max_delete_ratio: float
) -> None:
    """Raise `DeleteGuardError` when a table's deletions / live rows exceed the max (AD-21)."""
    ratios = {table: deletions[table] / count for table, count in live.items() if count > 0}
    offending = {table: ratio for table, ratio in ratios.items() if ratio > max_delete_ratio}
    if offending:
        listed = ", ".join(f"{table} {ratio:.3f}" for table, ratio in offending.items())
        raise DeleteGuardError(
            f"planned deletions exceed max_delete_ratio {max_delete_ratio}: {listed}", ratios
        )


def plan_refresh(
    snapshot: TargetSnapshot,
    conn: Connection,
    source_system: str,
    max_delete_ratio: float,
) -> RefreshPlan:
    """Check `snapshot` (AD-21), compare it with the stored rows and plan its writes.

    Writes nothing. Raises `InvalidSnapshotError` on a duplicate `source_key` within a type,
    a `*_key` that names no record of the referenced type, a `parent_key` cycle, or a
    `funding_key` whose funding is in another project tree than the row's project; these
    checks run before `conn` is used. Then reads, through `conn`, the stored rows of
    `source_system` only (INV-8) and classifies each record as created, updated, restored or
    unchanged, and each stored live key missing from the snapshot as deleted. Raises
    `DeleteGuardError` when, for one table with live rows, the planned deletions divided by
    its live rows exceed `max_delete_ratio`.
    """
    _check_unique(snapshot)
    _check_references(snapshot)
    _roots({o.source_key: o.parent_key for o in snapshot.organisations}, organisation.name)
    project_root = _roots({p.source_key: p.parent_key for p in snapshot.projects}, project.name)
    funding_root = {f.source_key: project_root[f.project_key] for f in snapshot.fundings}
    _check_cross_tree(snapshot.participations, participation.name, project_root, funding_root)
    _check_cross_tree(
        snapshot.organisation_roles, organisation_role.name, project_root, funding_root
    )

    stored = {table.name: _read_stored(conn, table, source_system) for table in TARGET_TABLES}
    deleted: dict[str, tuple[str, ...]] = {}
    for name, table in _FIELD_TABLES.items():
        present = {r.source_key for r in _records(snapshot, name)}
        deleted[table.name] = tuple(sorted(stored[table.name].live - present))
    _check_delete_guard(
        {t: len(keys) for t, keys in deleted.items()},
        {t: len(s.live) for t, s in stored.items()},
        max_delete_ratio,
    )

    def writes(table: Table, records: Iterable[BaseModel]) -> _Writes:
        return _classify(table, _rows(records, source_system), stored[table.name])

    entities = _Transaction(
        label="organisations and persons",
        writes=(writes(organisation, snapshot.organisations), writes(person, snapshot.persons)),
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
            writes=tuple(writes(table, records) for table, records in tables.items()),
        )
        for root, tables in by_tree.items()
    )

    # FKs are deferred, so the order is cosmetic: referrers first.
    deletions = _Transaction(
        label="soft deletions",
        writes=tuple(
            _Writes(table=table, deleted=deleted[table.name]) for table in reversed(TARGET_TABLES)
        ),
    )

    planned: RefreshCounts = {table.name: TableCounts() for table in TARGET_TABLES}
    for transaction in (entities, *trees, deletions):
        for w in transaction.writes:
            planned[w.table.name] = _add(planned[w.table.name], w.counts)
    return RefreshPlan(
        planned=planned,
        _source_system=source_system,
        _entities=entities,
        _trees=trees,
        _deletions=deletions,
    )


def _add(a: TableCounts, b: TableCounts) -> TableCounts:
    return TableCounts(
        created=a.created + b.created,
        updated=a.updated + b.updated,
        deleted=a.deleted + b.deleted,
        restored=a.restored + b.restored,
    )


def _update_params(row: dict[str, Any]) -> dict[str, Any]:
    values = {k: v for k, v in row.items() if k not in _IDENTITY}
    return values | {"b_source_system": row["source_system"], "b_source_key": row["source_key"]}


def _write(conn: Connection, w: _Writes, source_system: str) -> None:
    table = w.table
    if w.created:
        conn.execute(table.insert(), list(w.created))
    if w.updated or w.restored:
        statement = (
            table.update()
            .where(
                table.c.source_system == bindparam("b_source_system"),
                table.c.source_key == bindparam("b_source_key"),
            )
            .values(updated_at=func.now(), deleted_at=None)
        )
        conn.execute(statement, [_update_params(row) for row in (*w.updated, *w.restored)])
    if w.deleted:
        conn.execute(
            table.update()
            .where(
                table.c.source_system == source_system,
                table.c.source_key
                == any_(bindparam("deleted_keys", list(w.deleted), type_=ARRAY(Text))),
                table.c.deleted_at.is_(None),
            )
            .values(deleted_at=func.now(), updated_at=func.now())
        )


def apply_plan(
    plan: RefreshPlan,
    engine: Engine,
    on_progress: Callable[[RefreshCounts], None],
) -> RefreshCounts:
    """Write `plan` in the AD-19 phases and return the applied counts.

    Phase 1 writes the creations, updates and restorations of organisations and persons in
    one transaction. Phase 2 writes those of each project tree in its own transaction, in
    `source_key` order of the root project. Phase 3 writes every soft deletion in one
    transaction, opened only after phases 1 and 2 have committed (E02-REQ-19). `updated_at`
    takes the transaction time on each written row; no other row is touched, and no row is
    ever deleted (INV-7). A transaction with nothing to write is not opened. `on_progress`
    receives the applied counts after each commit. IF a transaction fails, THEN it rolls
    back, no later transaction runs, and the error propagates.
    """
    applied: RefreshCounts = {table.name: TableCounts() for table in TARGET_TABLES}
    for transaction in (plan._entities, *plan._trees, plan._deletions):
        if transaction.empty:
            continue
        with engine.begin() as conn:
            for w in transaction.writes:
                _write(conn, w, plan._source_system)
        for w in transaction.writes:
            applied[w.table.name] = _add(applied[w.table.name], w.counts)
        on_progress(dict(applied))
    return applied

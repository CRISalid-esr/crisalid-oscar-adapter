"""Phased writes of a refresh plan (AD-19, E02-REQ-15, -16, -18 to -20, INV-7)."""

from collections.abc import Iterator
from dataclasses import replace
from typing import Any

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError

from coa.plugins import TargetSnapshot
from coa.sync import (
    RefreshCounts,
    RefreshPlan,
    TableCounts,
    apply_plan,
    fingerprint,
    plan_refresh,
)
from coa.target.tables import TARGET_TABLES
from tests.conftest import TargetDatabase
from tests.snapshots import two_tree_snapshot

SYSTEM = "oscar-test"


@pytest.fixture
def engine(target_db: TargetDatabase) -> Iterator[Engine]:
    target_db.upgrade()
    engine = target_db.owner_engine()
    yield engine
    engine.dispose()


def _plan(engine: Engine, snapshot: TargetSnapshot, ratio: float = 0.2) -> RefreshPlan:
    with engine.connect() as conn:
        return plan_refresh(snapshot, conn, SYSTEM, ratio)


def _rows(engine: Engine, table: str) -> list[Any]:
    with engine.connect() as conn:
        return list(conn.execute(text(f"select * from coa.{table} order by source_key")))


def test_apply_plan_writes_every_record_in_phases(engine: Engine) -> None:
    snapshot = two_tree_snapshot()
    progress: list[RefreshCounts] = []
    applied = apply_plan(_plan(engine, snapshot), engine, progress.append)

    assert [{t: c.created for t, c in p.items() if c.created} for p in progress] == [
        {"organisation": 2, "person": 1},
        {
            "organisation": 2,
            "person": 1,
            "project": 2,
            "funding": 1,
            "participation": 1,
            "organisation_role": 1,
            "file_version": 1,
        },
        {
            "organisation": 2,
            "person": 1,
            "project": 3,
            "funding": 2,
            "participation": 2,
            "organisation_role": 1,
            "file_version": 1,
        },
    ]
    assert applied == progress[-1]
    assert applied["project"] == TableCounts(created=3)

    records = {
        r.source_key: r
        for name in (
            "organisations",
            "persons",
            "projects",
            "fundings",
            "participations",
            "organisation_roles",
            "file_versions",
        )
        for r in getattr(snapshot, name)
    }
    times: dict[str, Any] = {}
    for table in TARGET_TABLES:
        for row in _rows(engine, table.name):
            assert row.source_system == SYSTEM
            assert row.fingerprint == fingerprint(records[row.source_key])
            assert row.created_at == row.updated_at
            assert row.deleted_at is None
            times[row.source_key] = row.created_at

    # One transaction per phase-2 tree, committed in source_key order of the root.
    tree_1 = {
        "oscar:project:1",
        "oscar:workpackage:1",
        "oscar:activity:1",
        "oscar:activityperson:1",
        "oscar:activityorganization:1",
        "oscar:contractdocument:1",
    }
    tree_2 = {"oscar:project:2", "oscar:activity:2", "oscar:activityperson:2"}
    entities = {"oscar:organization:1", "oscar:organization:2", "oscar:person:1"}
    assert len({times[k] for k in entities}) == 1
    assert len({times[k] for k in tree_1}) == 1
    assert len({times[k] for k in tree_2}) == 1
    assert times["oscar:person:1"] < times["oscar:project:1"] < times["oscar:project:2"]


def test_canonical_values_are_written(engine: Engine) -> None:
    apply_plan(_plan(engine, two_tree_snapshot()), engine, lambda _: None)
    (alpha,) = [r for r in _rows(engine, "project") if r.source_key == "oscar:project:1"]
    assert [s["label"] for s in alpha.subjects] == ["One", "Two"]


# E02-REQ-18: a failed tree leaves earlier phases and trees committed
def test_failure_in_the_second_tree_keeps_earlier_transactions(engine: Engine) -> None:
    snapshot = two_tree_snapshot(second_tree_amount_without_currency=True)
    progress: list[RefreshCounts] = []
    with pytest.raises(IntegrityError, match="funding_currency_check"):
        apply_plan(_plan(engine, snapshot), engine, progress.append)

    assert len(progress) == 2
    keys = {t.name: [r.source_key for r in _rows(engine, t.name)] for t in TARGET_TABLES}
    assert keys == {
        "organisation": ["oscar:organization:1", "oscar:organization:2"],
        "person": ["oscar:person:1"],
        "project": ["oscar:project:1", "oscar:workpackage:1"],
        "funding": ["oscar:activity:1"],
        "participation": ["oscar:activityperson:1"],
        "organisation_role": ["oscar:activityorganization:1"],
        "file_version": ["oscar:contractdocument:1"],
    }


def _by_key(engine: Engine) -> dict[str, Any]:
    return {r.source_key: r for t in TARGET_TABLES for r in _rows(engine, t.name)}


def _nonzero(counts: RefreshCounts) -> dict[str, TableCounts]:
    return {t: c for t, c in counts.items() if c != TableCounts()}


# E02-REQ-12 to -15, E02-REQ-19, INV-7: edit, delete, then restore
def test_second_apply_updates_deletes_and_restores(engine: Engine) -> None:
    snapshot = two_tree_snapshot()
    apply_plan(_plan(engine, snapshot), engine, lambda _: None)
    first = _by_key(engine)

    beta = snapshot.projects[0].model_copy(update={"name": "Beta 2"})
    edited = replace(snapshot, projects=(beta, *snapshot.projects[1:]), file_versions=())
    progress: list[RefreshCounts] = []
    applied = apply_plan(_plan(engine, edited, ratio=1.0), engine, progress.append)

    # Phase 1 and tree 1 have no write: tree 2, then phase 3 last.
    assert [_nonzero(p) for p in progress] == [
        {"project": TableCounts(updated=1)},
        {"project": TableCounts(updated=1), "file_version": TableCounts(deleted=1)},
    ]
    assert applied == progress[-1]
    second = _by_key(engine)
    assert len(second) == len(first)
    updated, deleted = second["oscar:project:2"], second["oscar:contractdocument:1"]
    assert updated.name == "Beta 2"
    assert updated.fingerprint == fingerprint(beta)
    assert updated.created_at == first["oscar:project:2"].created_at
    assert updated.updated_at > first["oscar:project:2"].updated_at
    assert updated.deleted_at is None
    assert deleted.deleted_at is not None
    assert deleted.deleted_at == deleted.updated_at > updated.updated_at
    assert deleted.fingerprint == first["oscar:contractdocument:1"].fingerprint
    for key, row in first.items():
        if key not in {"oscar:project:2", "oscar:contractdocument:1"}:
            assert second[key] == row

    document = snapshot.file_versions[0].model_copy(update={"file_name": "alpha-v2.pdf"})
    back = replace(edited, file_versions=(document,))
    progress = []
    applied = apply_plan(_plan(engine, back), engine, progress.append)

    assert [_nonzero(p) for p in progress] == [{"file_version": TableCounts(restored=1)}]
    third = _by_key(engine)
    restored = third["oscar:contractdocument:1"]
    assert restored.deleted_at is None
    assert restored.file_name == "alpha-v2.pdf"
    assert restored.fingerprint == fingerprint(document)
    assert restored.updated_at > deleted.updated_at
    assert restored.created_at == first["oscar:contractdocument:1"].created_at
    for key, row in second.items():
        if key != "oscar:contractdocument:1":
            assert third[key] == row

    # Unchanged rerun: no transaction, no write.
    progress = []
    assert _nonzero(apply_plan(_plan(engine, back), engine, progress.append)) == {}
    assert progress == []
    assert _by_key(engine) == third


# E02-REQ-19, -20: a failed tree leaves planned soft deletions unwritten
def test_failure_in_the_second_tree_sets_no_deleted_at(engine: Engine) -> None:
    snapshot = two_tree_snapshot()
    apply_plan(_plan(engine, snapshot), engine, lambda _: None)

    broken = two_tree_snapshot(second_tree_amount_without_currency=True)
    lab = broken.organisations[1].model_copy(update={"name": "Laboratoire 2"})
    alpha = broken.projects[1].model_copy(update={"name": "Alpha 2"})
    broken = replace(
        broken,
        organisations=(broken.organisations[0], lab),
        projects=(broken.projects[0], alpha, broken.projects[2]),
        organisation_roles=(),
    )
    plan = _plan(engine, broken, ratio=1.0)
    assert plan.planned["organisation_role"] == TableCounts(deleted=1)
    assert plan.planned["funding"] == TableCounts(updated=1)

    progress: list[RefreshCounts] = []
    with pytest.raises(IntegrityError, match="funding_currency_check"):
        apply_plan(plan, engine, progress.append)

    assert len(progress) == 2
    rows = _by_key(engine)
    assert rows["oscar:organization:2"].name == "Laboratoire 2"
    assert rows["oscar:project:1"].name == "Alpha 2"
    assert rows["oscar:activity:2"].amount is None
    assert all(row.deleted_at is None for row in rows.values())

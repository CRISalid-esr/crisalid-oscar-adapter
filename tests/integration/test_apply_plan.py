"""Phased writes of a refresh plan into an empty target (AD-19, E02-REQ-16, E02-REQ-18)."""

from typing import Any, cast

import pytest
from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import IntegrityError

from coa.sync import RefreshCounts, TableCounts, apply_plan, fingerprint, plan_refresh
from coa.target.tables import TARGET_TABLES
from tests.conftest import TargetDatabase
from tests.snapshots import two_tree_snapshot

SYSTEM = "oscar-test"
NO_CONN = cast(Connection, None)


@pytest.fixture
def engine(target_db: TargetDatabase) -> Any:
    target_db.upgrade()
    engine = target_db.owner_engine()
    yield engine
    engine.dispose()


def _rows(engine: Engine, table: str) -> list[Any]:
    with engine.connect() as conn:
        return list(conn.execute(text(f"select * from coa.{table} order by source_key")))


def test_apply_plan_writes_every_record_in_phases(engine: Engine) -> None:
    snapshot = two_tree_snapshot()
    progress: list[RefreshCounts] = []
    applied = apply_plan(plan_refresh(snapshot, NO_CONN, SYSTEM, 0.2), engine, progress.append)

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
    apply_plan(plan_refresh(two_tree_snapshot(), NO_CONN, SYSTEM, 0.2), engine, lambda _: None)
    (alpha,) = [r for r in _rows(engine, "project") if r.source_key == "oscar:project:1"]
    assert [s["label"] for s in alpha.subjects] == ["One", "Two"]


# E02-REQ-18: a failed tree leaves earlier phases and trees committed
def test_failure_in_the_second_tree_keeps_earlier_transactions(engine: Engine) -> None:
    snapshot = two_tree_snapshot(second_tree_amount_without_currency=True)
    progress: list[RefreshCounts] = []
    with pytest.raises(IntegrityError, match="funding_currency_check"):
        apply_plan(plan_refresh(snapshot, NO_CONN, SYSTEM, 0.2), engine, progress.append)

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

"""`plan_refresh` against stored rows: classification and delete guard (E02-REQ-12 to -17).

Rows are synthetic (INV-4).
"""

from collections.abc import Iterator
from dataclasses import replace
from typing import Any

import pytest
from sqlalchemy import Engine, text

from coa.plugins import TargetSnapshot
from coa.sync import DeleteGuardError, RefreshPlan, TableCounts, apply_plan, plan_refresh
from coa.target.records import OrganisationRecord
from coa.target.tables import TARGET_TABLES
from tests.conftest import TargetDatabase
from tests.snapshots import two_tree_snapshot

SYSTEM = "oscar-test"
OTHER = "oscar-other"
NOTHING = {table.name: TableCounts() for table in TARGET_TABLES}


@pytest.fixture
def engine(target_db: TargetDatabase) -> Iterator[Engine]:
    target_db.upgrade()
    engine = target_db.owner_engine()
    yield engine
    engine.dispose()


def _plan(
    engine: Engine, snapshot: TargetSnapshot, system: str = SYSTEM, ratio: float = 0.2
) -> RefreshPlan:
    with engine.connect() as conn:
        return plan_refresh(snapshot, conn, system, ratio)


def _apply(
    engine: Engine, snapshot: TargetSnapshot, system: str = SYSTEM, ratio: float = 1.0
) -> None:
    apply_plan(_plan(engine, snapshot, system, ratio), engine, lambda _: None)


def _changed(plan: RefreshPlan) -> dict[str, TableCounts]:
    return {table: counts for table, counts in plan.planned.items() if counts != TableCounts()}


def _all_rows(engine: Engine) -> list[Any]:
    with engine.connect() as conn:
        return [
            tuple(row)
            for table in TARGET_TABLES
            for row in conn.execute(text(f"select * from coa.{table.name} order by id"))
        ]


def _without_document(snapshot: TargetSnapshot) -> TargetSnapshot:
    return replace(snapshot, file_versions=())


def test_valid_snapshot_on_empty_target_plans_every_record_as_creation(engine: Engine) -> None:
    assert _plan(engine, two_tree_snapshot()).planned == {
        "organisation": TableCounts(created=2),
        "person": TableCounts(created=1),
        "project": TableCounts(created=3),
        "funding": TableCounts(created=2),
        "participation": TableCounts(created=2),
        "organisation_role": TableCounts(created=1),
        "file_version": TableCounts(created=1),
    }


def test_empty_snapshot_on_empty_target_plans_nothing(engine: Engine) -> None:
    assert _plan(engine, TargetSnapshot()).planned == NOTHING


def test_same_source_key_in_two_types_is_accepted(engine: Engine) -> None:
    snapshot = two_tree_snapshot()
    shared = replace(
        snapshot,
        organisations=(*snapshot.organisations, OrganisationRecord(source_key="oscar:person:1")),
    )
    assert _plan(engine, shared).planned["organisation"] == TableCounts(created=3)


def test_funding_of_an_ancestor_in_the_same_tree_is_accepted(engine: Engine) -> None:
    # oscar:activityperson:1 sits on the work package and funds through its parent's activity.
    _plan(engine, two_tree_snapshot())


# E02-REQ-12, -15
def test_unchanged_rerun_plans_nothing(engine: Engine) -> None:
    _apply(engine, two_tree_snapshot())
    assert _plan(engine, two_tree_snapshot()).planned == NOTHING


def test_edit_is_planned_as_update(engine: Engine) -> None:
    snapshot = two_tree_snapshot()
    _apply(engine, snapshot)
    beta = snapshot.projects[0].model_copy(update={"name": "Beta 2"})
    edited = replace(snapshot, projects=(beta, *snapshot.projects[1:]))
    assert _changed(_plan(engine, edited)) == {"project": TableCounts(updated=1)}


# E02-REQ-13
def test_missing_live_key_is_planned_as_deletion(engine: Engine) -> None:
    _apply(engine, two_tree_snapshot())
    plan = _plan(engine, _without_document(two_tree_snapshot()), ratio=1.0)
    assert _changed(plan) == {"file_version": TableCounts(deleted=1)}


def test_still_missing_key_plans_nothing(engine: Engine) -> None:
    _apply(engine, two_tree_snapshot())
    _apply(engine, _without_document(two_tree_snapshot()))
    assert _plan(engine, _without_document(two_tree_snapshot()), ratio=0.0).planned == NOTHING


# E02-REQ-14
@pytest.mark.parametrize("new_values", [False, True])
def test_returning_key_is_planned_as_restoration(engine: Engine, new_values: bool) -> None:
    snapshot = two_tree_snapshot()
    _apply(engine, snapshot)
    _apply(engine, _without_document(snapshot))
    back = snapshot
    if new_values:
        document = snapshot.file_versions[0].model_copy(update={"file_name": "alpha-v2.pdf"})
        back = replace(snapshot, file_versions=(document,))
    assert _changed(_plan(engine, back)) == {"file_version": TableCounts(restored=1)}


# INV-8
def test_rows_of_another_source_system_are_ignored(engine: Engine) -> None:
    _apply(engine, two_tree_snapshot(), system=OTHER)
    plan = _plan(engine, two_tree_snapshot(), ratio=0.0)
    assert plan.planned == _plan(engine, two_tree_snapshot(), system="unused").planned
    assert all(c.updated == c.deleted == c.restored == 0 for c in plan.planned.values())

    # An empty snapshot of SYSTEM deletes none of OTHER's rows, and the guard ignores them.
    assert _plan(engine, TargetSnapshot(), ratio=0.0).planned == NOTHING

    before = _all_rows(engine)
    apply_plan(plan, engine, lambda _: None)
    after = _all_rows(engine)
    assert all(row in after for row in before)


# E02-REQ-17
def test_delete_guard_trips_and_reports_every_ratio(engine: Engine) -> None:
    snapshot = two_tree_snapshot()
    _apply(engine, snapshot)
    before = _all_rows(engine)
    shrunk = replace(
        _without_document(snapshot), organisation_roles=(), projects=snapshot.projects[:2]
    )
    # Dropping the work package also drops its participation: keep the snapshot valid.
    shrunk = replace(shrunk, participations=snapshot.participations[1:])

    with pytest.raises(DeleteGuardError) as raised:
        _plan(engine, shrunk)

    assert raised.value.ratios == {
        "organisation": 0.0,
        "person": 0.0,
        "project": pytest.approx(1 / 3),
        "funding": 0.0,
        "participation": 0.5,
        "organisation_role": 1.0,
        "file_version": 1.0,
    }
    message = str(raised.value)
    for table in ("project", "participation", "organisation_role", "file_version"):
        assert table in message
    assert "funding" not in message
    assert _all_rows(engine) == before


def test_delete_guard_passes_at_the_exact_ratio(engine: Engine) -> None:
    snapshot = two_tree_snapshot()
    _apply(engine, snapshot)
    shrunk = replace(snapshot, participations=snapshot.participations[1:])
    assert _changed(_plan(engine, shrunk, ratio=0.5)) == {"participation": TableCounts(deleted=1)}
    with pytest.raises(DeleteGuardError):
        _plan(engine, shrunk, ratio=0.49)


def test_delete_guard_skips_a_table_with_no_live_rows(engine: Engine) -> None:
    snapshot = two_tree_snapshot()
    _apply(engine, snapshot)
    _apply(engine, _without_document(snapshot))
    # file_version holds only a soft-deleted row: no ratio, no trip even at max 0.
    shrunk = replace(_without_document(snapshot), participations=snapshot.participations[1:])
    with pytest.raises(DeleteGuardError) as raised:
        _plan(engine, shrunk, ratio=0.0)
    assert "file_version" not in raised.value.ratios
    assert raised.value.ratios["participation"] == 0.5
    assert _plan(engine, _without_document(snapshot), ratio=0.0).planned == NOTHING

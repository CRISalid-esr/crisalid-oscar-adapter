"""`coa refresh` end to end with `COA_INSTITUTION=paris1` (E03-REQ-01, E05-REQ-13 to
-22, SC-3, INV-6, INV-8).

Each test changes to a temporary directory, so a developer `.env` is never read. Rows are
synthetic (INV-4). Every run's stdout is checked to be JSON lines sharing one `run_id`.
"""

import dataclasses
import json
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import coa_paris1
import pytest
from coa_paris1 import Paris1Plugin
from sqlalchemy import URL, text
from sqlalchemy.orm import Session
from typer.testing import CliRunner

from coa import cli
from coa.plugins import PluginFactory, TargetSnapshot, load_plugin
from coa.target.records import ParticipationRecord
from coa.target.tables import TARGET_TABLES
from coa.target.vocab import ParticipationRole
from tests.conftest import OscarDatabase, TargetDatabase

ROWS_SQL = Path(__file__).with_name("paris1_rows.sql")
SOURCE_SYSTEM = "oscar-test"
ROOT_TYPES = "COA_PARIS1_ROOT_ACTIVITY_TYPES"
OLD_ROOT_TYPE = "COA_PARIS1_ROOT_ACTIVITY_TYPE"


@dataclass(frozen=True)
class Env:
    target: TargetDatabase
    oscar: OscarDatabase

    def rows(self, table: str) -> list[Any]:
        engine = self.target.owner_engine()
        with engine.connect() as conn:
            rows = list(conn.execute(text(f"select * from coa.{table} order by source_key")))
        engine.dispose()
        return rows

    def counts(self) -> dict[str, int]:
        return {t.name: len(self.rows(t.name)) for t in TARGET_TABLES}

    def by_key(self) -> dict[str, Any]:
        return {r.source_key: r for t in TARGET_TABLES for r in self.rows(t.name)}

    def runs(self) -> list[Any]:
        """Run rows, oldest first."""
        engine = self.target.owner_engine()
        with engine.connect() as conn:
            rows = list(conn.execute(text("select * from coa_internal.run order by started_at")))
        engine.dispose()
        return rows


def _url(url: URL) -> str:
    return url.render_as_string(hide_password=False)


@pytest.fixture
def env(
    target_db: TargetDatabase,
    oscar_db: OscarDatabase,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> Iterator[Env]:
    target_db.upgrade()
    oscar_db.execute(ROWS_SQL.read_text(encoding="utf-8"))
    monkeypatch.chdir(tmp_path)
    for name in (
        "COA_CDB_ROLE",
        "COA_OSCAR_TIMEZONE",
        "COA_MAX_DELETE_RATIO",
        ROOT_TYPES,
        OLD_ROOT_TYPE,
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("COA_INSTITUTION", "paris1")
    monkeypatch.setenv("COA_SOURCE_SYSTEM", SOURCE_SYSTEM)
    monkeypatch.setenv("COA_OSCAR_DATABASE_URL", _url(oscar_db.reader_url))
    monkeypatch.setenv("COA_TARGET_DATABASE_URL", _url(target_db.owner_url))
    yield Env(target_db, oscar_db)


def _run() -> tuple[int, str, uuid.UUID, list[dict[str, Any]]]:
    """Run `coa refresh`; check every stdout line is JSON with one shared `run_id`."""
    result = CliRunner().invoke(cli.app, ["refresh"])
    lines = result.stdout.splitlines()
    assert lines, result.output
    events = [json.loads(line) for line in lines]
    assert all(isinstance(event, dict) for event in events)
    run_ids = {event["run_id"] for event in events}
    assert len(run_ids) == 1, run_ids
    return result.exit_code, result.output, uuid.UUID(run_ids.pop()), events


def _counts_of(run: Any) -> dict[str, dict[str, int]]:
    """Per-table counts of a run row, without the all-zero kinds."""
    return {
        table: {kind: n for kind, n in counts.items() if n}
        for table, counts in run.counts.items()
        if any(counts.values())
    }


# E03-REQ-01, INV-6: the entry point loads through coa.institutions
def test_paris1_loads_by_name(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv(ROOT_TYPES, raising=False)
    monkeypatch.delenv(OLD_ROOT_TYPE, raising=False)
    factory = load_plugin("paris1")
    assert factory is coa_paris1.create_plugin
    plugin = factory()
    assert isinstance(plugin, Paris1Plugin)
    assert plugin.root_activity_types == ("Subventions", "Appels à projets internes")


# SC-3, INV-8: refresh end to end, then an unchanged rerun changes nothing
def test_paris1_refresh_end_to_end_and_idempotent(env: Env) -> None:
    code, output, first_run, events = _run()
    assert code == 0, output
    assert env.counts() == {
        "organisation": 5,
        "person": 2,
        "project": 4,
        "funding": 6,
        "participation": 6,
        "organisation_role": 4,
        "file_version": 2,
    }
    for row in env.rows("funding"):
        assert row.source_system == SOURCE_SYSTEM
    out_of_scope = [e for e in events if e["event"] == "activities out of scope"]
    assert [(e["status"], e["count"]) for e in out_of_scope] == [(0, 2), ("null", 1)]
    (currency,) = [e for e in events if e["event"] == "unmapped currency"]
    assert (currency["label"], currency["count"], currency["level"]) == ("Couronne", 1, "warning")
    first = env.by_key()
    assert first["oscar:project:1"].status == "ongoing"
    assert first["oscar:activity:2"].amount == Decimal("1234.56")
    assert first["oscar:workpackage:1"].parent_key == "oscar:project:1"
    assert first["oscar:workpackageperson:1"].planned_hours == Decimal("120.00")
    assert first["oscar:organization:20"].parent_key is None
    (cycle,) = [e for e in events if e["event"] == "organisation parent cycle broken"]
    assert (cycle["source_key"], cycle["level"]) == ("oscar:organization:20", "warning")

    code, output, second_run, _ = _run()
    assert code == 0, output
    assert env.by_key() == first

    runs = env.runs()
    assert [r.id for r in runs] == [first_run, second_run]
    assert all(r.status == "succeeded" and r.institution == "paris1" for r in runs)
    assert _counts_of(runs[0]) == {
        "organisation": {"created": 5},
        "person": {"created": 2},
        "project": {"created": 4},
        "funding": {"created": 6},
        "participation": {"created": 6},
        "organisation_role": {"created": 4},
        "file_version": {"created": 2},
    }
    assert _counts_of(runs[1]) == {}
    assert (runs[1].created, runs[1].updated, runs[1].deleted, runs[1].restored) == (0, 0, 0, 0)


def _failed_without_writing(env: Env) -> str:
    """Run `coa refresh`, check it fails and leaves the target tables as they are; its error."""
    before = env.by_key()
    code, output, run_id, _ = _run()
    assert code == 1, output
    assert env.by_key() == before
    run = env.runs()[-1]
    assert (run.id, run.status, run.counts) == (run_id, "failed", {})
    assert isinstance(run.error, str)
    return run.error


# E05-REQ-19, -20, AD-29: a root label that does not match one type exactly fails the run
@pytest.mark.parametrize(
    ("defect", "matches"),
    [
        ("UPDATE activitytype SET label = 'Autre' WHERE id = 4", 0),
        (
            "INSERT INTO activitytype (id, status, label, lft, rgt) "
            "VALUES (6, 1, 'Appels à projets internes', 11, 12)",
            2,
        ),
        ("UPDATE activitytype SET label = 'Appels à projets internes ' WHERE id = 4", 0),
    ],
    ids=["missing", "duplicated", "trailing-space"],
)
def test_root_label_problems_fail_the_run(env: Env, defect: str, matches: int) -> None:
    code, output, _, _ = _run()
    assert code == 0, output
    assert env.counts()["funding"] == 6
    env.oscar.execute(defect)
    error = _failed_without_writing(env)
    assert error.startswith("RootActivityTypeError: ")
    assert f"'Appels à projets internes' matches {matches} " in error


# E05-REQ-16, -17: an invalid list fails the run with the setting's name
@pytest.mark.parametrize("value", ["[]", '["Subventions", "  "]', "Subventions", '"Subventions"'])
def test_invalid_root_types_fail_the_run(
    env: Env, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv(ROOT_TYPES, value)
    error = _failed_without_writing(env)
    assert sum(env.counts().values()) == 0
    assert error.startswith("ValidationError: ")
    assert ROOT_TYPES in error


# E05-REQ-18: the replaced setting is refused wherever it is set
@pytest.mark.parametrize("case", ["environment", "dotenv", "empty", "beside-new"])
def test_replaced_setting_fails_the_run(
    env: Env, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, case: str
) -> None:
    if case == "dotenv":
        (tmp_path / ".env").write_text(f"{OLD_ROOT_TYPE}=Subventions\n", encoding="utf-8")
    else:
        monkeypatch.setenv(OLD_ROOT_TYPE, "" if case == "empty" else "Subventions")
    if case == "beside-new":
        monkeypatch.setenv(ROOT_TYPES, '["Subventions"]')
    error = _failed_without_writing(env)
    assert sum(env.counts().values()) == 0
    assert error.startswith("ValidationError: ")
    assert ROOT_TYPES in error


# E05-REQ-21, -22: the refresh log holds type labels and counts only
def test_type_exclusions_in_the_refresh_log(env: Env) -> None:
    env.oscar.execute(
        "INSERT INTO activity (id, status, label, project_id, activitytype_id) VALUES "
        "(100, 200, 'Prestation terminée', 4, 3), (101, 101, 'Sans projet', NULL, 3), "
        "(102, 0, 'Statut non mappé', 4, NULL)"
    )
    code, output, _, events = _run()
    assert code == 0, output
    lines = [e for e in events if e["event"] == "activities out of root types"]
    assert [(e["activity_type"], e["count"]) for e in lines] == [("Prestations", 2), ("null", 1)]
    for line in lines:
        assert set(line) == {"event", "level", "timestamp", "run_id", "activity_type", "count"}


# INV-8: widening the scope keeps every key and deletes nothing
def test_widened_scope_keeps_existing_records(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    env.oscar.execute(
        "INSERT INTO project (id, label) VALUES (10, 'Projet Epsilon');"
        "INSERT INTO activity (id, status, project_id, activitytype_id) VALUES "
        "(100, 101, 10, 4), (101, 200, 10, 5)"
    )
    monkeypatch.setenv(ROOT_TYPES, '["Subventions"]')
    code, output, _, _ = _run()
    assert code == 0, output
    before = env.by_key()

    monkeypatch.delenv(ROOT_TYPES)
    code, output, _, _ = _run()
    assert code == 0, output
    after = env.by_key()
    added = {"oscar:project:10", "oscar:activity:100", "oscar:activity:101"}
    assert set(after) - set(before) == added
    for key, row in before.items():
        assert after[key] == row, key
    assert all(row.deleted_at is None for row in after.values())
    assert _counts_of(env.runs()[1]) == {"project": {"created": 1}, "funding": {"created": 2}}


# A project-level participation that the activity links no longer give, as a projectmember
# link gave it before E05 (Blaise has no manager role on any activity).
LOST_KEY = "oscar:participation:1:2:project_manager"


def _paris1_with_lost_participation(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make `coa refresh` load `paris1` plus the `LOST_KEY` participation."""

    class Plugin:
        def transform(self, session: Session) -> TargetSnapshot:
            snapshot = coa_paris1.create_plugin().transform(session)
            lost = ParticipationRecord(
                source_key=LOST_KEY,
                project_key="oscar:project:1",
                person_key="oscar:person:2",
                role=ParticipationRole.PROJECT_MANAGER,
                source_role_label="Manager de projet",
            )
            participations = sorted([*snapshot.participations, lost], key=lambda p: p.source_key)
            return dataclasses.replace(snapshot, participations=tuple(participations))

    def load(name: str) -> PluginFactory:
        assert name == "paris1"
        return Plugin

    monkeypatch.setattr(cli, "load_plugin", load)


# INV-7, INV-8, E05-REQ-09: a participation activity links no longer give is soft-deleted,
# every other key stays live and unchanged, and a rerun changes nothing
def test_lost_participation_is_soft_deleted(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    _paris1_with_lost_participation(monkeypatch)
    code, output, _, _ = _run()
    assert code == 0, output
    before = env.by_key()
    assert before[LOST_KEY].deleted_at is None

    monkeypatch.setattr(cli, "load_plugin", load_plugin)
    code, output, _, _ = _run()
    assert code == 0, output
    after = env.by_key()
    assert set(after) == set(before)
    assert after[LOST_KEY].deleted_at is not None
    for key, row in after.items():
        if key != LOST_KEY:
            assert row == before[key], key

    code, output, _, _ = _run()
    assert code == 0, output
    assert env.by_key() == after

    runs = env.runs()
    assert [r.status for r in runs] == ["succeeded"] * 3
    assert _counts_of(runs[0])["participation"] == {"created": 7}
    assert _counts_of(runs[1]) == {"participation": {"deleted": 1}}
    assert _counts_of(runs[2]) == {}

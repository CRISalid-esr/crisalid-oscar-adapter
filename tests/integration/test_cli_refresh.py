"""`coa refresh` end to end against the fixture Oscar schema (E02-REQ-06 to -25, SC-2).

Each test changes to a temporary directory, so a developer `.env` is never read.
Rows here are synthetic (INV-4). Every run's stdout is checked to be JSON lines sharing one
`run_id` (E02-REQ-24).
"""

import json
import subprocess
import sys
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from coa_stub import StubPlugin
from pydantic import BaseModel
from sqlalchemy import URL, create_engine, text
from sqlalchemy.orm import Session
from typer.testing import CliRunner

import coa.oscar
import coa.oscar.documents
from coa import cli
from coa.plugins import PluginFactory, TargetSnapshot
from coa.sync import fingerprint
from coa.target.records import (
    FileVersionRecord,
    FundingRecord,
    OrganisationRecord,
    OrganisationRoleRecord,
    ParticipationRecord,
    PersonRecord,
    ProjectRecord,
)
from coa.target.tables import EXTRACTION_COLUMNS, TARGET_TABLES
from coa.target.vocab import ProjectKind
from tests.conftest import OscarDatabase, TargetDatabase
from tests.snapshots import two_tree_snapshot

SOURCE_SYSTEM = "oscar-stub"
UNREACHABLE = "postgresql+psycopg://nobody:none@127.0.0.1:1/none"
RECORD_TYPES: dict[str, type[BaseModel]] = {
    "organisation": OrganisationRecord,
    "person": PersonRecord,
    "project": ProjectRecord,
    "funding": FundingRecord,
    "participation": ParticipationRecord,
    "organisation_role": OrganisationRoleRecord,
    "file_version": FileVersionRecord,
}
BOOKKEEPING = {"id", "source_system", "created_at", "updated_at", "deleted_at", "fingerprint"}
NOT_IN_RECORDS = BOOKKEEPING | set(EXTRACTION_COLUMNS)
"""Row columns no record carries: bookkeeping and the extraction columns (AD-16)."""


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

    def run(self, run_id: uuid.UUID) -> Any:
        (row,) = [r for r in self.runs() if r.id == run_id]
        return row


@pytest.fixture
def env(
    target_db: TargetDatabase,
    oscar_db: OscarDatabase,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> Iterator[Env]:
    target_db.upgrade()
    oscar_db.load_rows()
    monkeypatch.chdir(tmp_path)
    for name in ("COA_CDB_ROLE", "COA_OSCAR_TIMEZONE", "COA_MAX_DELETE_RATIO"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("COA_INSTITUTION", "stub")
    monkeypatch.setenv("COA_SOURCE_SYSTEM", SOURCE_SYSTEM)
    monkeypatch.setenv("COA_OSCAR_DATABASE_URL", _url(oscar_db.reader_url))
    monkeypatch.setenv("COA_TARGET_DATABASE_URL", _url(target_db.owner_url))
    yield Env(target_db, oscar_db)


def _url(url: URL) -> str:
    return url.render_as_string(hide_password=False)


def _run() -> tuple[int, str, uuid.UUID]:
    """Run `coa refresh`; check every stdout line is JSON with one shared `run_id`."""
    result = CliRunner().invoke(cli.app, ["refresh"])
    lines = result.stdout.splitlines()
    assert lines, result.output
    events = [json.loads(line) for line in lines]
    assert all(isinstance(event, dict) for event in events)
    run_ids = {event["run_id"] for event in events}
    assert len(run_ids) == 1, run_ids
    return result.exit_code, result.output, uuid.UUID(run_ids.pop())


def _counts_of(run: Any) -> dict[str, dict[str, int]]:
    """Per-table counts of a run row, without the all-zero kinds."""
    return {
        table: {kind: n for kind, n in counts.items() if n}
        for table, counts in run.counts.items()
        if any(counts.values())
    }


def _assert_totals(run: Any) -> None:
    for kind in ("created", "updated", "deleted", "restored"):
        assert getattr(run, kind) == sum(c[kind] for c in run.counts.values())


def _assert_failed_before_writing(run: Any, error_class: str) -> None:
    assert run.status == "failed"
    assert run.ended_at is not None
    assert run.error.startswith(f"{error_class}: ")
    assert (run.created, run.updated, run.deleted, run.restored) == (None, None, None, None)
    assert run.counts == {}


def _use_plugin(monkeypatch: pytest.MonkeyPatch, transform: Any) -> None:
    class Plugin:
        def transform(self, session: Session) -> TargetSnapshot:
            snapshot: TargetSnapshot = transform(session)
            return snapshot

    def load(name: str) -> PluginFactory:
        assert name == "stub"
        return Plugin

    monkeypatch.setattr(cli, "load_plugin", load)


def _recomputed(table: str, row: Any) -> str:
    values = {k: v for k, v in row._mapping.items() if k not in NOT_IN_RECORDS}
    return fingerprint(RECORD_TYPES[table].model_validate(values))


def _no_documents(source_path: str, settings: Any = None) -> Any:
    raise AssertionError(f"coa refresh opened an Oscar document: {source_path}")


# E02-REQ-25, -16, -11, -23: the stub refresh, run without COA_CDB_ROLE, opens no document
def test_stub_refresh_end_to_end(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(coa.oscar, "open_document", _no_documents)
    monkeypatch.setattr(coa.oscar.documents, "open_document", _no_documents)
    code, output, run_id = _run()
    assert code == 0, output

    assert env.counts() == {
        "organisation": 3,
        "person": 2,
        "project": 3,
        "funding": 2,
        "participation": 2,
        "organisation_role": 2,
        "file_version": 1,
    }
    for table in TARGET_TABLES:
        for row in env.rows(table.name):
            assert row.source_system == SOURCE_SYSTEM
            assert len(row.fingerprint) == 64
            assert _recomputed(table.name, row) == row.fingerprint

    (lab,) = [r for r in env.rows("organisation") if r.source_key == "oscar:organization:2"]
    assert lab.parent_key == "oscar:organization:1"
    assert lab.type_label == "Laboratoire"
    (pi,) = [r for r in env.rows("participation") if r.source_key == "oscar:activityperson:1"]
    assert pi.funding_key == "oscar:activity:1"
    assert pi.role == "principal_investigator"
    assert pi.start_date == date(2026, 7, 1)
    (wp,) = [r for r in env.rows("project") if r.kind == "work_package"]
    assert wp.parent_key == "oscar:project:1"
    (alpha,) = [r for r in env.rows("funding") if r.source_key == "oscar:activity:1"]
    assert (alpha.amount, alpha.currency) == (Decimal("120000.50"), "EUR")
    (document,) = env.rows("file_version")
    assert document.uploaded_at == datetime(2026, 3, 15, 8, 30, tzinfo=UTC)
    assert document.confidential is True

    (run,) = env.runs()
    assert run.id == run_id
    assert (run.command, run.institution, run.source_system) == ("refresh", "stub", SOURCE_SYSTEM)
    assert run.status == "succeeded"
    assert run.ended_at >= run.started_at
    assert run.error is None


# E02-REQ-07: unknown plugin
def test_unknown_plugin_exits_2_without_connecting(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("COA_INSTITUTION", "nope")
    monkeypatch.setenv("COA_OSCAR_DATABASE_URL", UNREACHABLE)
    monkeypatch.setenv("COA_TARGET_DATABASE_URL", UNREACHABLE)
    code, output, _ = _run()
    assert code == 2, output
    assert "nope" in output
    assert "connection" not in output.lower()
    assert env.runs() == []


# CLI contract: missing setting
@pytest.mark.parametrize(
    "setting", ["COA_SOURCE_SYSTEM", "COA_INSTITUTION", "COA_OSCAR_DATABASE_URL"]
)
def test_missing_setting_exits_2_naming_it(
    env: Env, monkeypatch: pytest.MonkeyPatch, setting: str
) -> None:
    monkeypatch.delenv(setting)
    code, output, _ = _run()
    assert code == 2, output
    assert setting in output
    assert sum(env.counts().values()) == 0
    assert env.runs() == []


def test_invalid_setting_exits_2_naming_it(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COA_OSCAR_TIMEZONE", "Mars/Base")
    code, output, _ = _run()
    assert code == 2, output
    assert "COA_OSCAR_TIMEZONE" in output
    assert env.runs() == []


# E02-REQ-09, AD-24: plugin error
def test_plugin_error_exits_1_and_writes_nothing(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(session: Session) -> TargetSnapshot:
        raise RuntimeError("boom")

    _use_plugin(monkeypatch, boom)
    code, output, run_id = _run()
    assert code == 1, output
    assert "RuntimeError" in output
    assert "boom" in output
    assert sum(env.counts().values()) == 0
    run = env.run(run_id)
    _assert_failed_before_writing(run, "RuntimeError")
    assert run.error == "RuntimeError: boom"


def test_factory_error_exits_1(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken_factory() -> Any:
        raise ValueError("no factory")

    monkeypatch.setattr(cli, "load_plugin", lambda name: broken_factory)
    code, output, run_id = _run()
    assert code == 1, output
    assert "ValueError" in output
    _assert_failed_before_writing(env.run(run_id), "ValueError")


def test_plugin_import_error_exits_1(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    def failing_load(name: str) -> PluginFactory:
        raise ImportError("cannot import coa_stub")

    monkeypatch.setattr(cli, "load_plugin", failing_load)
    code, output, _ = _run()
    assert code == 1, output
    assert "ImportError" in output
    assert "cannot import coa_stub" in output
    assert sum(env.counts().values()) == 0
    assert env.runs() == []


def test_malformed_target_url_exits_1(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COA_TARGET_DATABASE_URL", "not a url")
    code, output, _ = _run()
    assert code == 1, output
    assert "ArgumentError" in output
    assert env.runs() == []


def _recording_plugin(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Use the stub plugin, recording each `transform` call."""
    calls: list[str] = []

    def recording(session: Session) -> TargetSnapshot:
        calls.append("transform")
        return StubPlugin().transform(session)

    _use_plugin(monkeypatch, recording)
    return calls


# AD-24: valid settings, target unreachable
def test_unreachable_target_exits_1_without_reading_oscar(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = _recording_plugin(monkeypatch)
    monkeypatch.setenv("COA_TARGET_DATABASE_URL", UNREACHABLE)
    code, output, _ = _run()
    assert code == 1, output
    assert "target unreachable" in output
    assert calls == []
    assert env.runs() == []


# E02-REQ-21, -22, AD-25: another refresh holds the lock
def test_lock_held_skips_and_exits_0(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _recording_plugin(monkeypatch)
    holder = env.target.owner_engine()
    with holder.connect() as conn:
        conn.execute(text("select pg_advisory_lock(:k)"), {"k": cli.REFRESH_LOCK_KEY})
        code, output, run_id = _run()
        conn.execute(text("select pg_advisory_unlock(:k)"), {"k": cli.REFRESH_LOCK_KEY})
    holder.dispose()

    assert code == 0, output
    assert "refresh skipped" in output
    assert calls == []
    assert sum(env.counts().values()) == 0
    (run,) = env.runs()
    assert run.id == run_id
    assert run.status == "skipped"
    assert run.ended_at is not None
    assert (run.created, run.updated, run.deleted, run.restored) == (None, None, None, None)
    assert run.counts == {}
    assert run.error is None


# E02-REQ-21: a finished run releases the lock; the next one takes it
def test_lock_released_after_run(env: Env) -> None:
    for _ in range(2):
        code, output, run_id = _run()
        assert code == 0, output
        assert env.run(run_id).status == "succeeded"
    engine = env.target.owner_engine()
    with engine.connect() as conn:
        held = conn.execute(
            text(
                "select count(*) from pg_locks where locktype = 'advisory' and database = "
                "(select oid from pg_database where datname = current_database())"
            )
        )
        assert held.scalar_one() == 0
    engine.dispose()


# AD-24: a running row left by a dead run is marked abandoned by the next run
def test_stale_running_row_is_abandoned(env: Env) -> None:
    stale, other = uuid.uuid4(), uuid.uuid4()
    engine = env.target.owner_engine()
    with engine.begin() as conn:
        conn.execute(
            text(
                "insert into coa_internal.run (id, command, started_at, status) values "
                "(:stale, 'refresh', now() - interval '1 hour', 'running'), "
                "(:other, 'extract generate', now() - interval '1 hour', 'running')"
            ),
            {"stale": stale, "other": other},
        )
    engine.dispose()

    code, output, run_id = _run()
    assert code == 0, output
    assert env.run(stale).status == "abandoned"
    assert env.run(stale).ended_at is None
    assert env.run(other).status == "running"
    assert env.run(run_id).status == "succeeded"


# E02-REQ-10, AD-21: invalid snapshot
@pytest.mark.parametrize(
    "defect", ["duplicate", "dangling", "cycle", "organisation-cycle", "cross-tree"]
)
def test_invalid_snapshot_exits_1_and_writes_nothing(
    env: Env, monkeypatch: pytest.MonkeyPatch, defect: str
) -> None:
    snapshot = two_tree_snapshot()
    if defect == "duplicate":
        snapshot = replace(snapshot, persons=snapshot.persons * 2)
    elif defect == "dangling":
        extra = FundingRecord(source_key="oscar:activity:9", project_key="oscar:project:9")
        snapshot = replace(snapshot, fundings=(*snapshot.fundings, extra))
    elif defect == "cycle":
        a = ProjectRecord(source_key="a", kind=ProjectKind.PROJECT, name="a", parent_key="b")
        b = ProjectRecord(source_key="b", kind=ProjectKind.PROJECT, name="b", parent_key="a")
        snapshot = replace(snapshot, projects=(*snapshot.projects, a, b))
    elif defect == "organisation-cycle":
        oa = OrganisationRecord(source_key="oa", parent_key="ob")
        ob = OrganisationRecord(source_key="ob", parent_key="oa")
        snapshot = replace(snapshot, organisations=(*snapshot.organisations, oa, ob))
    else:
        crossing = snapshot.participations[1].model_copy(update={"funding_key": "oscar:activity:1"})
        snapshot = replace(snapshot, participations=(snapshot.participations[0], crossing))

    _use_plugin(monkeypatch, lambda session: snapshot)
    code, output, run_id = _run()
    assert code == 1, output
    assert "InvalidSnapshotError" in output
    assert sum(env.counts().values()) == 0
    _assert_failed_before_writing(env.run(run_id), "InvalidSnapshotError")


# AD-24: an unexpected error after transform still marks the run failed
def test_unexpected_error_marks_run_failed(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken_plan(*args: Any) -> Any:
        raise KeyError("unexpected")

    monkeypatch.setattr(cli, "plan_refresh", broken_plan)
    code, output, run_id = _run()
    assert code == 1, output
    assert "refresh failed" in output
    _assert_failed_before_writing(env.run(run_id), "KeyError")


# E02-REQ-18, AD-24: a write error in the second tree
def test_write_error_exits_1_and_keeps_committed_trees(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    snapshot = two_tree_snapshot(second_tree_amount_without_currency=True)
    _use_plugin(monkeypatch, lambda session: snapshot)
    code, output, run_id = _run()
    assert code == 1, output
    assert "IntegrityError" in output
    assert [r.source_key for r in env.rows("project")] == [
        "oscar:project:1",
        "oscar:workpackage:1",
    ]
    assert len(env.rows("person")) == 1

    # The applied counts of phase 1 and the first tree, not the planned counts.
    run = env.run(run_id)
    assert run.status == "failed"
    assert run.ended_at is not None
    assert run.error.startswith("IntegrityError: ")
    assert _counts_of(run) == {table: {"created": n} for table, n in env.counts().items() if n}
    _assert_totals(run)
    assert run.created == sum(env.counts().values())


# E02-REQ-08: no schema coa write before transform returns; only the lock connection is open
def test_no_target_connection_during_transform(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[int] = []
    coa_rows: list[int] = []
    statuses: list[str] = []
    database = env.target.owner_url.database

    def watching(session: Session) -> TargetSnapshot:
        admin = create_engine(env.oscar.admin_url)
        with admin.connect() as conn:
            seen.append(
                conn.execute(
                    text("select count(*) from pg_stat_activity where datname = :d"),
                    {"d": database},
                ).scalar_one()
            )
        admin.dispose()
        coa_rows.append(sum(env.counts().values()))
        statuses.extend(run.status for run in env.runs())
        return StubPlugin().transform(session)

    _use_plugin(monkeypatch, watching)
    code, output, _ = _run()
    assert code == 0, output
    assert seen == [1]
    assert coa_rows == [0]
    assert statuses == ["running"]
    assert env.counts()["project"] == 3


EDIT_BETA = "UPDATE project SET label = 'Projet Beta modifié' WHERE id = 2;"
DELETE_DOCUMENT = "DELETE FROM contractdocument WHERE id = 1;"
INSERT_DOCUMENT = """
INSERT INTO contractdocument (id, grant_id, typedocument_id, path, filename, filetypemime,
                              filesize, version, dateupdoad, private, location, status) VALUES
    (1, 1, 1, 'documents/2026/alpha-v1.pdf', 'alpha.pdf', 'application/pdf', 2048, 1,
        '2026-03-15 09:30:00', true, 'local', 1);
"""
BETA = "oscar:project:2"
DOCUMENT = "oscar:contractdocument:1"


# SC-2, E02-REQ-12 to -15, -23, AD-27: unchanged rerun, edit and delete, then restore
def test_oscar_edits_deletes_and_restores_reach_the_next_refresh(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    code, output, created_run = _run()
    assert code == 0, output
    first = env.by_key()

    code, output, unchanged_run = _run()
    assert code == 0, output
    assert env.by_key() == first

    env.oscar.execute(EDIT_BETA + DELETE_DOCUMENT)
    monkeypatch.setenv("COA_MAX_DELETE_RATIO", "1")
    code, output, edited_run = _run()
    assert code == 0, output
    second = env.by_key()
    assert second[BETA].name == "Projet Beta modifié"
    assert second[BETA].updated_at > first[BETA].updated_at
    assert second[BETA].created_at == first[BETA].created_at
    assert second[DOCUMENT].deleted_at is not None
    assert second[DOCUMENT].deleted_at == second[DOCUMENT].updated_at
    for key, row in first.items():
        if key not in {BETA, DOCUMENT}:
            assert second[key] == row

    env.oscar.execute(INSERT_DOCUMENT)
    monkeypatch.delenv("COA_MAX_DELETE_RATIO")
    code, output, restored_run = _run()
    assert code == 0, output
    third = env.by_key()
    assert third[DOCUMENT].deleted_at is None
    assert third[DOCUMENT].updated_at > second[DOCUMENT].updated_at
    assert third[DOCUMENT].fingerprint == first[DOCUMENT].fingerprint
    for key, row in second.items():
        if key != DOCUMENT:
            assert third[key] == row

    # SC-2: one succeeded run row per refresh, counting the target rows written
    runs = env.runs()
    assert [r.id for r in runs] == [created_run, unchanged_run, edited_run, restored_run]
    assert all(r.status == "succeeded" and r.error is None for r in runs)
    for run in runs:
        assert set(run.counts) == {t.name for t in TARGET_TABLES}
        _assert_totals(run)
    assert _counts_of(runs[0]) == {table: {"created": n} for table, n in env.counts().items()}
    assert _counts_of(runs[1]) == {}
    assert _counts_of(runs[2]) == {"project": {"updated": 1}, "file_version": {"deleted": 1}}
    assert _counts_of(runs[3]) == {"file_version": {"restored": 1}}


# E02-REQ-17, AD-27, AD-24: the delete guard at its default ratio fails the run without writing
def test_delete_guard_exits_1_and_writes_nothing(env: Env) -> None:
    code, output, _ = _run()
    assert code == 0, output
    before = env.by_key()

    env.oscar.execute(EDIT_BETA + DELETE_DOCUMENT)
    code, output, run_id = _run()
    assert code == 1, output
    assert "DeleteGuardError" in output
    assert "file_version" in output
    assert "max_delete_ratio" in output
    assert env.by_key() == before
    _assert_failed_before_writing(env.run(run_id), "DeleteGuardError")


# INV-10: the refresh command loads no extraction code and no LLM client
def test_refresh_imports_no_extraction_code() -> None:
    code = (
        "import sys, coa.cli; "
        "loaded = [m for m in sys.modules if m.startswith(('coa.extraction', 'langchain', "
        "'openai', 'kreuzberg'))]; "
        "assert not loaded, loaded"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


# INV-10: coa refresh succeeds while ILaaS is unreachable
def test_refresh_succeeds_with_ilaas_unreachable(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COA_LLM_API_BASE", "http://127.0.0.1:1/v1")
    monkeypatch.setenv("COA_LLM_API_KEY", "test-key")
    monkeypatch.setenv("COA_LLM_MODEL", "test-model")
    code, output, run_id = _run()
    assert code == 0, output
    assert env.run(run_id).status == "succeeded"

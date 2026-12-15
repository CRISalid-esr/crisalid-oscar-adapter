"""`coa refresh` end to end against the fixture Oscar schema (E02-REQ-06 to -18, -25, SC-2).

Each test changes to a temporary directory, so a developer `.env` is never read.
Rows here are synthetic (INV-4).
"""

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
from coa.target.tables import TARGET_TABLES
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


def _run() -> tuple[int, str]:
    result = CliRunner().invoke(cli.app, ["refresh"])
    return result.exit_code, result.output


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
    values = {k: v for k, v in row._mapping.items() if k not in BOOKKEEPING}
    return fingerprint(RECORD_TYPES[table].model_validate(values))


# E02-REQ-25, -16, -11: the stub refresh, run without COA_CDB_ROLE
def test_stub_refresh_end_to_end(env: Env) -> None:
    code, output = _run()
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


# E02-REQ-07: unknown plugin
def test_unknown_plugin_exits_2_without_connecting(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("COA_INSTITUTION", "nope")
    monkeypatch.setenv("COA_OSCAR_DATABASE_URL", UNREACHABLE)
    monkeypatch.setenv("COA_TARGET_DATABASE_URL", UNREACHABLE)
    code, output = _run()
    assert code == 2, output
    assert "nope" in output
    assert "connection" not in output.lower()


# CLI contract: missing setting
@pytest.mark.parametrize(
    "setting", ["COA_SOURCE_SYSTEM", "COA_INSTITUTION", "COA_OSCAR_DATABASE_URL"]
)
def test_missing_setting_exits_2_naming_it(
    env: Env, monkeypatch: pytest.MonkeyPatch, setting: str
) -> None:
    monkeypatch.delenv(setting)
    code, output = _run()
    assert code == 2, output
    assert setting in output
    assert sum(env.counts().values()) == 0


def test_invalid_setting_exits_2_naming_it(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COA_OSCAR_TIMEZONE", "Mars/Base")
    code, output = _run()
    assert code == 2, output
    assert "COA_OSCAR_TIMEZONE" in output


# E02-REQ-09: plugin error
def test_plugin_error_exits_1_and_writes_nothing(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(session: Session) -> TargetSnapshot:
        raise RuntimeError("boom")

    _use_plugin(monkeypatch, boom)
    code, output = _run()
    assert code == 1, output
    assert "RuntimeError" in output
    assert "boom" in output
    assert sum(env.counts().values()) == 0


def test_factory_error_exits_1(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken_factory() -> Any:
        raise ValueError("no factory")

    monkeypatch.setattr(cli, "load_plugin", lambda name: broken_factory)
    code, output = _run()
    assert code == 1, output
    assert "ValueError" in output


def test_plugin_import_error_exits_1(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    def failing_load(name: str) -> PluginFactory:
        raise ImportError("cannot import coa_stub")

    monkeypatch.setattr(cli, "load_plugin", failing_load)
    code, output = _run()
    assert code == 1, output
    assert "ImportError" in output
    assert "cannot import coa_stub" in output
    assert sum(env.counts().values()) == 0


def test_malformed_target_url_exits_1(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COA_TARGET_DATABASE_URL", "not a url")
    code, output = _run()
    assert code == 1, output
    assert "ArgumentError" in output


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
    code, output = _run()
    assert code == 1, output
    assert "InvalidSnapshotError" in output
    assert sum(env.counts().values()) == 0


# E02-REQ-18: a write error in the second tree
def test_write_error_exits_1_and_keeps_committed_trees(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    snapshot = two_tree_snapshot(second_tree_amount_without_currency=True)
    _use_plugin(monkeypatch, lambda session: snapshot)
    code, output = _run()
    assert code == 1, output
    assert "IntegrityError" in output
    assert [r.source_key for r in env.rows("project")] == [
        "oscar:project:1",
        "oscar:workpackage:1",
    ]
    assert len(env.rows("person")) == 1


# E02-REQ-08: no connection to the intermediate database before transform returns
def test_no_target_connection_during_transform(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[int] = []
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
        return StubPlugin().transform(session)

    _use_plugin(monkeypatch, watching)
    code, output = _run()
    assert code == 0, output
    assert seen == [0]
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


# SC-2, E02-REQ-12 to -15, AD-27: unchanged rerun, edit and delete, then restore
def test_oscar_edits_deletes_and_restores_reach_the_next_refresh(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    code, output = _run()
    assert code == 0, output
    first = env.by_key()

    code, output = _run()
    assert code == 0, output
    assert env.by_key() == first

    env.oscar.execute(EDIT_BETA + DELETE_DOCUMENT)
    monkeypatch.setenv("COA_MAX_DELETE_RATIO", "1")
    code, output = _run()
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
    code, output = _run()
    assert code == 0, output
    third = env.by_key()
    assert third[DOCUMENT].deleted_at is None
    assert third[DOCUMENT].updated_at > second[DOCUMENT].updated_at
    assert third[DOCUMENT].fingerprint == first[DOCUMENT].fingerprint
    for key, row in second.items():
        if key != DOCUMENT:
            assert third[key] == row


# E02-REQ-17, AD-27: the delete guard at its default ratio fails the run without writing
def test_delete_guard_exits_1_and_writes_nothing(env: Env) -> None:
    code, output = _run()
    assert code == 0, output
    before = env.by_key()

    env.oscar.execute(EDIT_BETA + DELETE_DOCUMENT)
    code, output = _run()
    assert code == 1, output
    assert "DeleteGuardError" in output
    assert "file_version" in output
    assert "max_delete_ratio" in output
    assert env.by_key() == before

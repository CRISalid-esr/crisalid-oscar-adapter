"""Migration 0004: the internal run table `coa_internal.run` (AD-24, AD-17, AD-18).

Rows here are synthetic test values (INV-4).
"""

import re
import uuid
from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from coa.target.tables import RUN_STATUSES, TARGET_TABLES
from coa.target.version import TARGET_MODEL_VERSION
from tests.conftest import TargetDatabase

INSERT_RUN = (
    "insert into coa_internal.run (id, command, started_at, status) "
    "values (:id, 'refresh', now(), :status)"
)


@pytest.fixture
def owner(target_db: TargetDatabase) -> Iterator[Engine]:
    target_db.upgrade()
    engine = target_db.owner_engine()
    yield engine
    engine.dispose()


def _exists(engine: Engine, qualified: str) -> bool:
    with engine.connect() as conn:
        return conn.execute(text("select to_regclass(:t)"), {"t": qualified}).scalar() is not None


def _coa_tables(engine: Engine) -> set[str]:
    with engine.connect() as conn:
        rows = conn.execute(text("select tablename from pg_tables where schemaname = 'coa'"))
        return set(rows.scalars())


def _model_version(engine: Engine) -> str:
    with engine.connect() as conn:
        version: str = conn.execute(text("select model_version from coa.coa_meta")).scalar_one()
    return version


# AD-24: the head creates the table, with defaults
def test_head_creates_run_table(owner: Engine) -> None:
    assert _exists(owner, "coa_internal.run")
    run_id = uuid.uuid4()
    with owner.begin() as conn:
        conn.execute(text(INSERT_RUN), {"id": run_id, "status": "running"})
        row = conn.execute(text("select * from coa_internal.run")).one()
    assert row.id == run_id
    assert row.counts == {}
    assert (row.ended_at, row.created, row.error) == (None, None, None)


# AD-24: the status CHECK lists exactly RUN_STATUSES
def test_status_check_lists_run_statuses(owner: Engine) -> None:
    with owner.connect() as conn:
        definition = conn.execute(
            text("select pg_get_constraintdef(oid) from pg_constraint where conname = :n"),
            {"n": "run_status_check"},
        ).scalar_one()
    assert set(re.findall(r"'([a-z_]+)'", definition)) == set(RUN_STATUSES)


def test_status_check_refuses_unknown_status(owner: Engine) -> None:
    with owner.begin() as conn, pytest.raises(IntegrityError, match="run_status_check"):
        conn.execute(text(INSERT_RUN), {"id": uuid.uuid4(), "status": "paused"})


# AD-24: index on (command, started_at)
def test_command_started_index(owner: Engine) -> None:
    with owner.connect() as conn:
        definition = conn.execute(
            text(
                "select indexdef from pg_indexes "
                "where schemaname = 'coa_internal' and indexname = 'ix_run_command_started'"
            )
        ).scalar_one()
    assert "(command, started_at)" in definition


# AD-17: schema coa is unchanged, so the model version is unchanged
def test_model_version_unchanged(owner: Engine) -> None:
    assert _model_version(owner) == TARGET_MODEL_VERSION


# AD-17: downgrade to 0003 drops the run table and keeps schema coa
def test_downgrade_to_0003_drops_run_table(target_db: TargetDatabase) -> None:
    target_db.upgrade()
    target_db.downgrade("0003")
    engine = target_db.owner_engine()
    assert not _exists(engine, "coa_internal.run")
    assert _coa_tables(engine) == {"coa_meta", *(t.name for t in TARGET_TABLES)}
    assert _model_version(engine) == "0.1.0"  # 0004 left it as 0003 wrote it; 0005 restores it
    with engine.connect() as conn:
        head = conn.execute(text("select version_num from coa_internal.alembic_version"))
        assert head.scalar_one() == "0003"
    engine.dispose()


# AD-18: CDB cannot read the run table
def test_cdb_cannot_read_run_table(owner: Engine, target_db: TargetDatabase) -> None:
    cdb = target_db.cdb_engine()
    with cdb.connect() as conn, pytest.raises(ProgrammingError, match="permission denied"):
        conn.execute(text("select * from coa_internal.run"))
    cdb.dispose()

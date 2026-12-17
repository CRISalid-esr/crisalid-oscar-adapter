"""Migrations 0001 and 0002: schemas, coa_meta and CDB read-only access (INV-3, INV-9)."""

from collections.abc import Iterator

import pytest
from sqlalchemy import Connection, text
from sqlalchemy.exc import ProgrammingError

from tests.conftest import CDB_ROLE, TargetDatabase


@pytest.fixture
def migrated(target_db: TargetDatabase) -> TargetDatabase:
    target_db.upgrade()
    return target_db


@pytest.fixture
def cdb_conn(migrated: TargetDatabase) -> Iterator[Connection]:
    engine = migrated.cdb_engine()
    with engine.connect() as conn:
        yield conn
    engine.dispose()


def _schemas(db: TargetDatabase) -> set[str]:
    engine = db.owner_engine()
    with engine.connect() as conn:
        rows = conn.execute(text("select nspname from pg_namespace")).scalars().all()
    engine.dispose()
    return set(rows)


def _table_exists(db: TargetDatabase, qualified: str) -> bool:
    engine = db.owner_engine()
    with engine.connect() as conn:
        found = conn.execute(text("select to_regclass(:t)"), {"t": qualified}).scalar()
    engine.dispose()
    return found is not None


# E01-REQ-03: fresh upgrade
def test_upgrade_head_creates_schemas_meta_and_version_table(migrated: TargetDatabase) -> None:
    assert {"coa", "coa_internal"} <= _schemas(migrated)
    assert _table_exists(migrated, "coa.coa_meta")
    assert _table_exists(migrated, "coa_internal.alembic_version")
    assert not _table_exists(migrated, "public.alembic_version")
    engine = migrated.owner_engine()
    with engine.connect() as conn:
        version = conn.execute(text("select version_num from coa_internal.alembic_version"))
        assert version.scalar_one() == "0005"
        assert conn.execute(text("select count(*) from coa.coa_meta")).scalar_one() == 1
    engine.dispose()


# E01-REQ-11: CDB reads
def test_cdb_can_select_coa_meta(cdb_conn: Connection) -> None:
    assert cdb_conn.execute(text("select count(*) from coa.coa_meta")).scalar_one() == 1


# INV-3: CDB writes are refused
@pytest.mark.parametrize(
    "statement",
    [
        "insert into coa.coa_meta (id, model_version, migrated_at) values (1, '0.0.0', now())",
        "update coa.coa_meta set model_version = '9.9.9'",
        "delete from coa.coa_meta",
        "truncate coa.coa_meta",
        "create table coa.cdb_owned (id int)",
    ],
)
def test_cdb_cannot_write(cdb_conn: Connection, statement: str) -> None:
    with pytest.raises(ProgrammingError, match="permission denied"):
        cdb_conn.execute(text(statement))


# INV-3: CDB cannot reach coa_internal
def test_cdb_cannot_read_coa_internal(cdb_conn: Connection) -> None:
    with pytest.raises(ProgrammingError, match="permission denied"):
        cdb_conn.execute(text("select * from coa_internal.alembic_version"))


# E01-REQ-11: a table the owner adds later is readable by CDB
def test_cdb_can_select_future_table(migrated: TargetDatabase) -> None:
    owner = migrated.owner_engine()
    with owner.begin() as conn:
        conn.execute(text("create table coa.later_table (id int)"))
        conn.execute(text("insert into coa.later_table values (42)"))
    owner.dispose()
    cdb = migrated.cdb_engine()
    with cdb.connect() as conn:
        assert conn.execute(text("select id from coa.later_table")).scalar_one() == 42
    cdb.dispose()


# E01-REQ-11: a missing CDB role fails the migration and names the role
def test_missing_cdb_role_fails_and_rolls_back(target_db: TargetDatabase) -> None:
    missing = "coa_cdb_missing"
    with pytest.raises(RuntimeError, match=missing):
        target_db.upgrade(cdb_role=missing)
    assert not _table_exists(target_db, "coa.coa_meta")
    assert "coa" not in _schemas(target_db)


# INV-9: round trip
def test_upgrade_downgrade_upgrade_round_trip(target_db: TargetDatabase) -> None:
    target_db.upgrade()
    target_db.downgrade()

    assert "coa" not in _schemas(target_db)
    engine = target_db.owner_engine()
    with engine.connect() as conn:
        assert conn.execute(text("select count(*) from coa_internal.alembic_version")).scalar() == 0
        default_acls = conn.execute(
            text("select count(*) from pg_default_acl where defaclacl::text like :r"),
            {"r": f"%{CDB_ROLE}=%"},
        ).scalar_one()
        assert default_acls == 0
        internal_usage = conn.execute(
            text("select has_schema_privilege(:r, 'coa_internal', 'USAGE')"), {"r": CDB_ROLE}
        ).scalar_one()
        assert internal_usage is False
    engine.dispose()

    target_db.upgrade()
    assert _table_exists(target_db, "coa.coa_meta")
    cdb = target_db.cdb_engine()
    with cdb.connect() as conn:
        assert conn.execute(text("select count(*) from coa.coa_meta")).scalar_one() == 1
    cdb.dispose()


# AD-18: downgrading 0002 alone revokes every CDB privilege it granted
def test_downgrade_0002_revokes_cdb_privileges(target_db: TargetDatabase) -> None:
    target_db.upgrade()
    target_db.downgrade("0001")

    assert "coa" in _schemas(target_db)
    assert not _table_exists(target_db, "coa.coa_meta")
    engine = target_db.owner_engine()
    with engine.connect() as conn:
        usage = conn.execute(
            text("select has_schema_privilege(:r, 'coa', 'USAGE')"), {"r": CDB_ROLE}
        ).scalar_one()
        assert usage is False
        default_acls = conn.execute(
            text("select count(*) from pg_default_acl where defaclacl::text like :r"),
            {"r": f"%{CDB_ROLE}=%"},
        ).scalar_one()
        assert default_acls == 0
    engine.dispose()

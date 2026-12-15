"""Migration 0003: the seven target tables and the model version (E01-REQ-04 to -10).

Rows here are synthetic test values (INV-4).
"""

import re
from collections.abc import Iterator
from decimal import Decimal
from enum import StrEnum
from typing import Any

import pytest
from alembic import command
from sqlalchemy import Connection, Engine, Table, text
from sqlalchemy.exc import IntegrityError, ProgrammingError

from coa.target import tables
from coa.target.tables import TARGET_TABLES
from coa.target.version import TARGET_MODEL_VERSION
from coa.target.vocab import (
    FundingStatus,
    OrganisationRoleType,
    ParticipationRole,
    ProjectKind,
    ProjectStatus,
)
from tests.conftest import TargetDatabase

TABLE_NAMES = [t.name for t in TARGET_TABLES]
SYSTEM = "test-system"
OTHER_SYSTEM = "other-system"
FINGERPRINT = "0" * 64

MINIMAL_ROWS: dict[str, dict[str, Any]] = {
    "organisation": {"source_key": "oscar:organization:1"},
    "person": {"source_key": "oscar:person:1"},
    "project": {"source_key": "oscar:project:1", "kind": "project", "name": "Project"},
    "funding": {"source_key": "oscar:activity:1", "project_key": "oscar:project:1"},
    "participation": {
        "source_key": "oscar:activityperson:1",
        "project_key": "oscar:project:1",
        "person_key": "oscar:person:1",
        "role": "project_member",
    },
    "organisation_role": {
        "source_key": "oscar:activityorganization:1",
        "project_key": "oscar:project:1",
        "organisation_key": "oscar:organization:1",
        "role": "funder",
    },
    "file_version": {
        "source_key": "oscar:contractdocument:1",
        "funding_key": "oscar:activity:1",
        "source_path": "documents/1.pdf",
    },
}
"""One minimal valid row per table; together they satisfy every reference."""

REFERENCES = [
    ("organisation", "parent_key"),
    ("project", "parent_key"),
    ("funding", "project_key"),
    ("participation", "project_key"),
    ("participation", "funding_key"),
    ("participation", "person_key"),
    ("organisation_role", "project_key"),
    ("organisation_role", "funding_key"),
    ("organisation_role", "organisation_key"),
    ("file_version", "funding_key"),
]

VOCABULARY_COLUMNS: list[tuple[str, str, type[StrEnum]]] = [
    ("project", "kind", ProjectKind),
    ("project", "status", ProjectStatus),
    ("funding", "status", FundingStatus),
    ("participation", "role", ParticipationRole),
    ("organisation_role", "role", OrganisationRoleType),
]


def _table(name: str) -> Table:
    table = getattr(tables, name)
    assert isinstance(table, Table)
    return table


def _insert(conn: Connection, name: str, system: str = SYSTEM, **overrides: Any) -> None:
    row = {**MINIMAL_ROWS[name], "source_system": system, "fingerprint": FINGERPRINT, **overrides}
    conn.execute(_table(name).insert().values(**row))


def _insert_all(conn: Connection, system: str = SYSTEM) -> None:
    for name in TABLE_NAMES:
        _insert(conn, name, system)


@pytest.fixture
def migrated(target_db: TargetDatabase) -> TargetDatabase:
    target_db.upgrade()
    return target_db


@pytest.fixture
def owner(migrated: TargetDatabase) -> Iterator[Engine]:
    engine = migrated.owner_engine()
    yield engine
    engine.dispose()


def _coa_tables(engine: Engine) -> set[str]:
    with engine.connect() as conn:
        rows = conn.execute(text("select tablename from pg_tables where schemaname = 'coa'"))
        return set(rows.scalars())


# E01-REQ-09: fresh upgrade
def test_upgrade_head_creates_the_seven_tables(owner: Engine) -> None:
    assert _coa_tables(owner) == {"coa_meta", *TABLE_NAMES}
    with owner.connect() as conn:
        head = conn.execute(text("select version_num from coa_internal.alembic_version"))
        assert head.scalar_one() == "0004"


# E01-REQ-10: version at head
def test_model_version_at_head(owner: Engine) -> None:
    with owner.connect() as conn:
        rows = conn.execute(text("select id, model_version from coa.coa_meta")).all()
    assert [tuple(r) for r in rows] == [(1, TARGET_MODEL_VERSION)]


# E01-REQ-09: no drift between the head schema and tables.py
def test_autogenerate_finds_no_drift(migrated: TargetDatabase) -> None:
    command.check(migrated.alembic_config())


# E01-REQ-05, E01-REQ-07: bookkeeping columns, identity and defaults autogenerate skips
@pytest.mark.parametrize("name", TABLE_NAMES)
def test_bookkeeping_columns(owner: Engine, name: str) -> None:
    with owner.connect() as conn:
        rows = conn.execute(
            text(
                "select column_name, data_type, is_nullable, column_default, "
                "is_identity, identity_generation, character_maximum_length "
                "from information_schema.columns where table_schema = 'coa' and table_name = :t"
            ),
            {"t": name},
        ).all()
    columns = {r.column_name: r for r in rows}
    assert columns["id"].data_type == "bigint"
    assert (columns["id"].is_identity, columns["id"].identity_generation) == ("YES", "ALWAYS")
    for column in ("source_system", "source_key"):
        assert (columns[column].data_type, columns[column].is_nullable) == ("text", "NO")
    for column in ("created_at", "updated_at"):
        assert columns[column].data_type == "timestamp with time zone"
        assert columns[column].is_nullable == "NO"
        assert columns[column].column_default == "now()"
    assert columns["deleted_at"].data_type == "timestamp with time zone"
    assert columns["deleted_at"].is_nullable == "YES"
    assert columns["fingerprint"].data_type == "character"
    assert columns["fingerprint"].character_maximum_length == 64
    assert columns["fingerprint"].is_nullable == "NO"
    for column in ("identifiers", "subjects"):
        if column in columns:
            assert columns[column].column_default == "'[]'::jsonb"
    if name == "file_version":
        assert columns["confidential"].column_default == "false"
        assert columns["uploaded_at"].data_type == "timestamp with time zone"
    for column, row in columns.items():
        if column.endswith("_date"):
            assert row.data_type == "date"


# E01-REQ-06: duplicate identity
@pytest.mark.parametrize("name", TABLE_NAMES)
def test_duplicate_source_key_is_refused(owner: Engine, name: str) -> None:
    with owner.begin() as conn:
        _insert_all(conn)
    with owner.connect() as conn, pytest.raises(IntegrityError, match=f"{name}_source_uq"):
        _insert(conn, name)


# E01-REQ-06: same key, other system
def test_same_source_key_in_other_system_is_accepted(owner: Engine) -> None:
    with owner.begin() as conn:
        _insert_all(conn, SYSTEM)
        _insert_all(conn, OTHER_SYSTEM)
    with owner.connect() as conn:
        for name in TABLE_NAMES:
            count = conn.execute(text(f"select count(*) from coa.{name}")).scalar_one()
            assert count == 2


# E01-REQ-04: dangling reference refused at commit
@pytest.mark.parametrize(("name", "column"), REFERENCES)
def test_dangling_reference_is_refused_at_commit(owner: Engine, name: str, column: str) -> None:
    with owner.begin() as conn:
        _insert_all(conn)
    with pytest.raises(IntegrityError, match=f"{name}_{column}_fk"), owner.begin() as conn:
        _insert(conn, name, source_key="dangling", **{column: "oscar:missing:1"})


# E01-REQ-04: child before parent, same transaction
def test_child_before_parent_commits(owner: Engine) -> None:
    with owner.begin() as conn:
        for name in reversed(TABLE_NAMES):
            _insert(conn, name)
    with owner.connect() as conn:
        assert conn.execute(text("select count(*) from coa.file_version")).scalar_one() == 1


# INV-7: delete of a referenced row is refused at once
def test_delete_referenced_project_is_refused(owner: Engine) -> None:
    with owner.begin() as conn:
        _insert(conn, "project")
        _insert(conn, "funding")
    with owner.connect() as conn, pytest.raises(IntegrityError, match="funding_project_key_fk"):
        conn.execute(text("delete from coa.project"))


# E01-REQ-04, AD-15: every vocabulary CHECK lists exactly its enum
@pytest.mark.parametrize(("name", "column", "vocabulary"), VOCABULARY_COLUMNS)
def test_vocabulary_check_matches_enum(
    owner: Engine, name: str, column: str, vocabulary: type[StrEnum]
) -> None:
    with owner.connect() as conn:
        definition = conn.execute(
            text(
                "select pg_get_constraintdef(c.oid) from pg_constraint c "
                "join pg_namespace n on n.oid = c.connamespace "
                "where n.nspname = 'coa' and c.conname = :c"
            ),
            {"c": f"{name}_{column}_check"},
        ).scalar_one()
    assert re.findall(r"'([^']*)'::text", definition) == [v.value for v in vocabulary]


@pytest.mark.parametrize(("name", "column", "vocabulary"), VOCABULARY_COLUMNS)
def test_value_outside_vocabulary_is_refused(
    owner: Engine, name: str, column: str, vocabulary: type[StrEnum]
) -> None:
    with owner.begin() as conn:
        _insert_all(conn)
    with owner.connect() as conn, pytest.raises(IntegrityError, match=f"{name}_{column}_check"):
        _insert(conn, name, source_key="outside", **{column: "not_in_vocabulary"})


# E01-REQ-04: currency rule
def test_amount_without_currency_is_refused(owner: Engine) -> None:
    with owner.begin() as conn:
        _insert(conn, "project")
    with owner.connect() as conn, pytest.raises(IntegrityError, match="funding_currency_check"):
        _insert(conn, "funding", amount=Decimal("1000.00"), currency=None)


def test_amount_with_currency_is_accepted(owner: Engine) -> None:
    with owner.begin() as conn:
        _insert(conn, "project")
        _insert(conn, "funding", amount=Decimal("1000.00"), currency="EUR")


# INV-3: CDB reads each table and cannot write
@pytest.mark.parametrize("name", TABLE_NAMES)
def test_cdb_selects_but_cannot_insert(migrated: TargetDatabase, name: str) -> None:
    owner = migrated.owner_engine()
    with owner.begin() as conn:
        _insert_all(conn)
    owner.dispose()
    cdb = migrated.cdb_engine()
    with cdb.connect() as conn:
        assert conn.execute(text(f"select count(*) from coa.{name}")).scalar_one() == 1
    with cdb.connect() as conn, pytest.raises(ProgrammingError, match="permission denied"):
        _insert(conn, name, source_key="cdb")
    cdb.dispose()


# INV-9: round trip through 0002
def test_round_trip_through_0002(target_db: TargetDatabase) -> None:
    target_db.upgrade()
    target_db.downgrade("0002")
    engine = target_db.owner_engine()
    assert _coa_tables(engine) == {"coa_meta"}
    with engine.connect() as conn:
        assert conn.execute(text("select count(*) from coa.coa_meta")).scalar_one() == 0
        head = conn.execute(text("select version_num from coa_internal.alembic_version"))
        assert head.scalar_one() == "0002"

    target_db.upgrade()
    assert _coa_tables(engine) == {"coa_meta", *TABLE_NAMES}
    with engine.connect() as conn:
        version = conn.execute(text("select model_version from coa.coa_meta")).scalar_one()
        assert version == TARGET_MODEL_VERSION
    engine.dispose()

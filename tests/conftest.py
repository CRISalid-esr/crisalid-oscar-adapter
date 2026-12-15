"""Shared fixtures: one PostgreSQL container per session, a fresh database per test.

Roles and passwords here are synthetic test values (INV-4).
"""

import os
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import URL, Engine, create_engine, make_url, text
from testcontainers.community.postgres import PostgresContainer

from coa.oscar import OscarSettings
from coa.target.settings import TargetSettings

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
OSCAR_SCHEMA_SQL = FIXTURES / "oscar_schema.sql"
OSCAR_ROWS_SQL = FIXTURES / "oscar_rows.sql"

OWNER_ROLE = "coa_owner"
OWNER_PASSWORD = "coa_owner_test_password"
CDB_ROLE = "coa_cdb"
CDB_PASSWORD = "coa_cdb_test_password"
OSCAR_READER_ROLE = "oscar_reader"
OSCAR_READER_PASSWORD = "oscar_reader_test_password"


@dataclass(frozen=True)
class TargetDatabase:
    """A fresh intermediate database owned by the non-superuser owner role."""

    owner_url: URL
    cdb_url: URL

    def settings(self, cdb_role: str = CDB_ROLE) -> TargetSettings:
        return TargetSettings(
            target_database_url=self.owner_url.render_as_string(hide_password=False),
            cdb_role=cdb_role,
        )

    def alembic_config(self, cdb_role: str = CDB_ROLE) -> Config:
        config = Config(str(ALEMBIC_INI))
        config.attributes["settings"] = self.settings(cdb_role)
        return config

    def upgrade(self, revision: str = "head", cdb_role: str = CDB_ROLE) -> None:
        command.upgrade(self.alembic_config(cdb_role), revision)

    def downgrade(self, revision: str = "base", cdb_role: str = CDB_ROLE) -> None:
        command.downgrade(self.alembic_config(cdb_role), revision)

    def owner_engine(self) -> Engine:
        return create_engine(self.owner_url)

    def cdb_engine(self) -> Engine:
        return create_engine(self.cdb_url)


@pytest.fixture(scope="session")
def admin_url() -> Iterator[URL]:
    image = os.environ.get("COA_TEST_POSTGRES_IMAGE", "postgres:18")
    with PostgresContainer(image, driver="psycopg") as postgres:
        url = make_url(postgres.get_connection_url())
        engine = create_engine(url, isolation_level="AUTOCOMMIT")
        with engine.connect() as conn:
            conn.execute(text(f"CREATE ROLE {OWNER_ROLE} LOGIN PASSWORD '{OWNER_PASSWORD}'"))
            conn.execute(text(f"CREATE ROLE {CDB_ROLE} LOGIN PASSWORD '{CDB_PASSWORD}'"))
            conn.execute(
                text(f"CREATE ROLE {OSCAR_READER_ROLE} LOGIN PASSWORD '{OSCAR_READER_PASSWORD}'")
            )
        engine.dispose()
        yield url


@pytest.fixture
def target_db(admin_url: URL) -> Iterator[TargetDatabase]:
    name = f"coa_test_{uuid.uuid4().hex[:12]}"
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f"CREATE DATABASE {name} OWNER {OWNER_ROLE}"))
    db = TargetDatabase(
        owner_url=admin_url.set(database=name, username=OWNER_ROLE, password=OWNER_PASSWORD),
        cdb_url=admin_url.set(database=name, username=CDB_ROLE, password=CDB_PASSWORD),
    )
    yield db
    with admin.connect() as conn:
        conn.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
    admin.dispose()


@dataclass(frozen=True)
class OscarDatabase:
    """A fresh fixture Oscar database: `oscar_schema.sql` loaded, no rows.

    `admin_url` is a superuser that may write (to insert synthetic rows); `reader_url` is the
    `SELECT`-only role COA connects as (INV-1).
    """

    admin_url: URL
    reader_url: URL

    def execute(self, sql: str) -> None:
        """Run `sql`, one or more statements, as the admin."""
        conninfo = self.admin_url.set(drivername="postgresql").render_as_string(hide_password=False)
        with psycopg.connect(conninfo, autocommit=True) as conn:
            conn.execute(sql.encode())

    def load_rows(self) -> None:
        """Insert the synthetic rows of `tests/fixtures/oscar_rows.sql`."""
        self.execute(OSCAR_ROWS_SQL.read_text(encoding="utf-8"))

    def settings(self, *, as_admin: bool = False, **overrides: object) -> OscarSettings:
        url = self.admin_url if as_admin else self.reader_url
        values: dict[str, object] = {
            "oscar_database_url": url.render_as_string(hide_password=False)
        }
        return OscarSettings(**(values | overrides))  # type: ignore[arg-type]

    def admin_engine(self) -> Engine:
        return create_engine(self.admin_url)


@pytest.fixture
def oscar_db(admin_url: URL) -> Iterator[OscarDatabase]:
    name = f"oscar_test_{uuid.uuid4().hex[:12]}"
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f"CREATE DATABASE {name}"))
    db = OscarDatabase(
        admin_url=admin_url.set(database=name),
        reader_url=admin_url.set(
            database=name, username=OSCAR_READER_ROLE, password=OSCAR_READER_PASSWORD
        ),
    )
    db.execute(OSCAR_SCHEMA_SQL.read_text(encoding="utf-8"))
    db.execute(
        f"GRANT CONNECT ON DATABASE {name} TO {OSCAR_READER_ROLE};"
        f"GRANT USAGE ON SCHEMA public TO {OSCAR_READER_ROLE};"
        f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {OSCAR_READER_ROLE};"
    )
    yield db
    with admin.connect() as conn:
        conn.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
    admin.dispose()

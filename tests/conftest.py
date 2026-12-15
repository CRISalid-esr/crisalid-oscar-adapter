"""Shared fixtures: one PostgreSQL container per session, a fresh database per test.

Roles and passwords here are synthetic test values (INV-4).
"""

import os
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import URL, Engine, create_engine, make_url, text
from testcontainers.community.postgres import PostgresContainer

from coa.target.settings import TargetSettings

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"

OWNER_ROLE = "coa_owner"
OWNER_PASSWORD = "coa_owner_test_password"
CDB_ROLE = "coa_cdb"
CDB_PASSWORD = "coa_cdb_test_password"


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

"""`oscar_session()`: one `REPEATABLE READ READ ONLY` Oscar transaction (AD-23, INV-1)."""

from collections.abc import Iterator
from contextlib import contextmanager
from zoneinfo import ZoneInfo

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from coa.oscar.settings import OscarSettings
from coa.oscar.types import oscar_zone


@contextmanager
def oscar_session(settings: OscarSettings | None = None) -> Iterator[Session]:
    """Yield a `Session` in one read-only, repeatable-read transaction on Oscar.

    The transaction lasts the whole block, so every query reads one consistent Oscar state.
    `OscarTimestamp` values read in the block carry `COA_OSCAR_TIMEZONE`. On exit the
    transaction always rolls back, and the session and its engine are closed. The caller
    never commits, rolls back or closes the session.
    """
    settings = settings if settings is not None else OscarSettings()  # type: ignore[call-arg]
    engine = create_engine(
        settings.oscar_database_url,
        poolclass=NullPool,
        isolation_level="REPEATABLE READ",
        execution_options={"postgresql_readonly": True},
    )
    try:
        with (
            oscar_zone(ZoneInfo(settings.oscar_timezone)),
            Session(engine, autoflush=False, expire_on_commit=False) as session,
        ):
            session.begin()
            try:
                yield session
            finally:
                session.rollback()
    finally:
        engine.dispose()

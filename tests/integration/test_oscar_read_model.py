"""Oscar read model: fixture schema, read-only session and time zone (AD-23, E02-REQ-01 to -03,
E02-REQ-26, INV-1). Rows here are synthetic (INV-4)."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import MetaData, create_engine, func, select, text
from sqlalchemy.exc import DBAPIError, ProgrammingError
from sqlalchemy.orm import configure_mappers

from coa.oscar import ActivityPerson, ContractDocument, OscarBase, OscarTimestamp, oscar_session
from tests.conftest import OscarDatabase

PARIS = ZoneInfo("Europe/Paris")


def _columns(metadata: MetaData) -> dict[str, set[str]]:
    return {name: {c.name for c in table.columns} for name, table in metadata.tables.items()}


# E02-REQ-26: the fixture schema holds exactly the mapped tables and columns
def test_fixture_schema_matches_the_mapped_classes(oscar_db: OscarDatabase) -> None:
    configure_mappers()
    engine = oscar_db.admin_engine()
    reflected = MetaData()
    reflected.reflect(engine)
    engine.dispose()
    assert _columns(reflected) == _columns(OscarBase.metadata)


# E02-REQ-02: one REPEATABLE READ READ ONLY transaction
def test_session_is_read_only_repeatable_read(oscar_db: OscarDatabase) -> None:
    with oscar_session(oscar_db.settings()) as session:
        assert session.execute(text("show transaction_read_only")).scalar_one() == "on"
        isolation = session.execute(text("show transaction_isolation")).scalar_one()
        assert isolation == "repeatable read"


@pytest.mark.parametrize("as_admin", [False, True], ids=["select-only role", "role with insert"])
def test_insert_through_the_session_is_refused_by_read_only(
    oscar_db: OscarDatabase, as_admin: bool
) -> None:
    with (
        oscar_session(oscar_db.settings(as_admin=as_admin)) as session,
        pytest.raises(DBAPIError, match="read-only transaction"),
    ):
        session.execute(text("insert into currency (id, label, symbol) values (9, 'X', 'X')"))
    assert _count(oscar_db, "currency") == 0


def test_reader_role_is_select_only(oscar_db: OscarDatabase) -> None:
    engine = create_engine(oscar_db.reader_url)
    with engine.connect() as conn:
        assert conn.execute(text("select count(*) from currency")).scalar_one() == 0
        with pytest.raises(ProgrammingError, match="permission denied"):
            conn.execute(text("insert into currency (id, label, symbol) values (9, 'X', 'X')"))
    engine.dispose()


def test_session_reads_one_consistent_state(oscar_db: OscarDatabase) -> None:
    with oscar_session(oscar_db.settings()) as session:
        assert session.scalar(select(func.count()).select_from(ContractDocument)) == 0
        oscar_db.execute("insert into currency (id, label, symbol) values (1, 'Euro', 'E')")
        assert session.execute(text("select count(*) from currency")).scalar_one() == 0
    assert _count(oscar_db, "currency") == 1


def _count(oscar_db: OscarDatabase, table: str) -> int:
    engine = oscar_db.admin_engine()
    with engine.connect() as conn:
        count: int = conn.execute(text(f"select count(*) from {table}")).scalar_one()
    engine.dispose()
    return count


# E02-REQ-03: Oscar timestamps are local time in COA_OSCAR_TIMEZONE
def test_timestamp_reads_as_aware_paris_time(oscar_db: OscarDatabase) -> None:
    oscar_db.execute(
        "insert into activityperson (id, datestart, dateend) "
        "values (1, '2026-07-01 12:00:00', '2026-01-15 12:00:00')"
    )
    with oscar_session(oscar_db.settings()) as session:
        link = session.get_one(ActivityPerson, 1)
        start, end = link.datestart, link.dateend
    assert start == datetime(2026, 7, 1, 12, 0, tzinfo=PARIS)
    assert start is not None and start.utcoffset() == timedelta(hours=2)
    assert start.isoformat() == "2026-07-01T12:00:00+02:00"
    assert end is not None and end.utcoffset() == timedelta(hours=1)


def test_timestamp_follows_the_configured_zone(oscar_db: OscarDatabase) -> None:
    oscar_db.execute("insert into activityperson (id, datestart) values (1, '2026-07-01 12:00')")
    with oscar_session(oscar_db.settings(oscar_timezone="UTC")) as session:
        start = session.get_one(ActivityPerson, 1).datestart
        bound = session.scalar(
            select(ActivityPerson.id).where(
                ActivityPerson.datestart == datetime(2026, 7, 1, 12, 0, tzinfo=UTC)
            )
        )
    assert start == datetime(2026, 7, 1, 12, 0, tzinfo=UTC)
    assert bound == 1


def test_timestamp_defaults_to_paris_outside_a_session() -> None:
    value = OscarTimestamp().process_result_value(datetime(2026, 7, 1, 12, 0), dialect=None)  # type: ignore[arg-type]
    assert value is not None and value.tzinfo == PARIS

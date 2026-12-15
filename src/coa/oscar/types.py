"""`OscarTimestamp`: Oscar `timestamp without time zone` read as an aware datetime (E02-REQ-03)."""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import TIMESTAMP, Dialect
from sqlalchemy.types import TypeDecorator

DEFAULT_ZONE = ZoneInfo("Europe/Paris")
"""Zone attached outside `oscar_session()`."""

_zone: ContextVar[ZoneInfo] = ContextVar("coa_oscar_zone", default=DEFAULT_ZONE)


@contextmanager
def oscar_zone(zone: ZoneInfo) -> Iterator[None]:
    """Attach `zone` to every `OscarTimestamp` read for the duration of the block."""
    token = _zone.set(zone)
    try:
        yield
    finally:
        _zone.reset(token)


def current_zone() -> ZoneInfo:
    """The zone `OscarTimestamp` attaches now."""
    return _zone.get()


class OscarTimestamp(TypeDecorator[datetime]):
    """A `timestamp without time zone` holding local time in `COA_OSCAR_TIMEZONE`.

    Read values come back timezone-aware in that zone. Aware values bound in a query are
    converted to that zone and made naive; naive values pass unchanged.
    """

    impl = TIMESTAMP(timezone=False)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None or value.tzinfo is None:
            return value
        return value.astimezone(_zone.get()).replace(tzinfo=None)

    def process_result_value(self, value: Any | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if not isinstance(value, datetime):
            raise TypeError(f"expected a datetime from the database, got {type(value).__name__}")
        return value.replace(tzinfo=_zone.get())

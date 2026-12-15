"""Settings of the Oscar connection and document access."""

from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class OscarSettings(BaseSettings):
    """Read from `COA_`-prefixed environment variables and an optional `.env` file."""

    model_config = SettingsConfigDict(env_prefix="COA_", env_file=".env", extra="ignore")

    oscar_database_url: str
    """Connection URL of a `SELECT`-only Oscar role (SQLAlchemy form)."""

    oscar_timezone: str = "Europe/Paris"
    """IANA zone of Oscar `timestamp without time zone` values (E01 AD-13)."""

    oscar_document_root: Path | None = None
    """Oscar `paths.document_oscar`; required by `open_document()` only."""

    @field_validator("oscar_timezone")
    @classmethod
    def _known_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as error:
            raise ValueError(f"unknown time zone {value!r}") from error
        return value

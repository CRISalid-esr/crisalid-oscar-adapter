"""Settings of `coa.sync`."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class SyncSettings(BaseSettings):
    """Read from `COA_`-prefixed environment variables and an optional `.env` file."""

    model_config = SettingsConfigDict(env_prefix="COA_", env_file=".env", extra="ignore")

    source_system: str = Field(min_length=1)
    """`source_system` written on every row, for example `oscar-<institution>` (E01 AD-16)."""

    max_delete_ratio: float = Field(default=0.2, ge=0.0)
    """Delete guard: highest share of a table's live rows one refresh may delete (AD-21)."""

"""Settings of the intermediate database connection and of the target model migrations."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class TargetConnectionSettings(BaseSettings):
    """Owner connection to the intermediate database.

    `coa refresh` reads only this class, so it does not need `COA_CDB_ROLE`.
    Read from `COA_`-prefixed environment variables and an optional `.env` file.
    """

    model_config = SettingsConfigDict(env_prefix="COA_", env_file=".env", extra="ignore")

    target_database_url: str
    """Owner connection URL of the intermediate database (SQLAlchemy form)."""


class TargetSettings(TargetConnectionSettings):
    """Connection to the intermediate database and the CDB role the migrations grant."""

    cdb_role: str
    """Name of the existing role CDB connects as; the migrations grant it read access."""

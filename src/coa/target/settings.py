"""Settings the target model migrations need."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class TargetSettings(BaseSettings):
    """Connection to the intermediate database and the CDB role to grant.

    Read from `COA_`-prefixed environment variables and an optional `.env` file.
    """

    model_config = SettingsConfigDict(env_prefix="COA_", env_file=".env", extra="ignore")

    target_database_url: str
    """Owner connection URL of the intermediate database (SQLAlchemy form)."""

    cdb_role: str
    """Name of the existing role CDB connects as; the migrations grant it read access."""

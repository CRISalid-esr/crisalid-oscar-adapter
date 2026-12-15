"""Settings of the Paris 1 plugin (AD-35): only the root activity type label."""

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from coa_paris1.mapping import DEFAULT_ROOT_ACTIVITY_TYPE


class Paris1Settings(BaseSettings):
    """Read from `COA_PARIS1_`-prefixed environment variables and an optional `.env` file."""

    model_config = SettingsConfigDict(env_prefix="COA_PARIS1_", env_file=".env", extra="ignore")

    root_activity_type: str = Field(default=DEFAULT_ROOT_ACTIVITY_TYPE)
    """Exact `activitytype.label` of the root type; scope takes the root and its descendants."""

    @field_validator("root_activity_type")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value

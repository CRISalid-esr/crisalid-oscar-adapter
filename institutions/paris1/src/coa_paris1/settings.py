"""Settings of the Paris 1 plugin (AD-35): only the root activity type labels."""

from typing import Annotated, Never

from pydantic import Field, Json, StringConstraints, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from coa_paris1.mapping import DEFAULT_ROOT_ACTIVITY_TYPES

type _Label = Annotated[str, StringConstraints(pattern=r"\S")]
"""A label with at least one non-space character, kept untrimmed."""


class Paris1Settings(BaseSettings):
    """Read from `COA_PARIS1_`-prefixed environment variables and an optional `.env` file.

    Each field's `validation_alias` is its full variable name, so validation errors show it.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    root_activity_types: Json[Annotated[tuple[_Label, ...], Field(min_length=1)]] = Field(
        default=DEFAULT_ROOT_ACTIVITY_TYPES,
        validation_alias="COA_PARIS1_ROOT_ACTIVITY_TYPES",
        validate_default=False,
    )
    """JSON list of exact `activitytype.label` values; scope takes these root types and their
    descendants (E05-REQ-16, -17)."""

    root_activity_type: str | None = Field(
        default=None, validation_alias="COA_PARIS1_ROOT_ACTIVITY_TYPE", validate_default=False
    )
    """Replaced by `root_activity_types`: refused when set, even empty (E05-REQ-18)."""

    @field_validator("root_activity_type", mode="before")
    @classmethod
    def _replaced(cls, value: object) -> Never:
        raise ValueError("replaced by COA_PARIS1_ROOT_ACTIVITY_TYPES, a JSON list of labels")

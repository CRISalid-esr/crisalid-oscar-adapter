"""Settings of `coa extract generate` (AD-39).

Read from `COA_`-prefixed environment variables and an optional `.env` file. Comma lists
(`COA_EXTRACT_DOCUMENT_TYPES`, `COA_EXTRACT_GENERATED_LANGUAGES`) are plain strings, split by
a validator rather than decoded as JSON.
"""

import re
from pathlib import Path
from typing import Annotated, Any

from pydantic import DirectoryPath, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

LANGUAGE_CODE = re.compile(r"^[a-z]{2,3}$")
"""ISO 639-1, or ISO 639-3 when no 639-1 code exists, after lowercasing."""


def _comma_list(value: Any) -> Any:
    if isinstance(value, str):
        return tuple(item.strip() for item in value.split(",") if item.strip())
    return value


def _unique(values: tuple[str, ...]) -> tuple[str, ...]:
    if not values:
        raise ValueError("must list at least one value")
    if len(set(values)) != len(values):
        raise ValueError("lists a value twice")
    return values


class ExtractionSettings(BaseSettings):
    """What `coa extract generate` reads, how it builds the prompt and where it writes."""

    model_config = SettingsConfigDict(env_prefix="COA_", env_file=".env", extra="ignore")

    target_database_url: str
    """Owner connection URL of the intermediate database (SQLAlchemy form)."""

    source_system: str = Field(min_length=1)
    """`generate` reads only rows of this `source_system`."""

    oscar_document_root: DirectoryPath
    """Oscar `paths.document_oscar`; `open_document()` reads files under it."""

    extract_document_types: Annotated[tuple[str, ...], NoDecode]
    """`typedocument` ids, comma-separated, whose file versions `generate` reads."""

    extract_prompt_template: Path | None = None
    """Institution prompt template; `None` means the packaged `default_prompt.md`."""

    extract_generated_languages: Annotated[tuple[str, ...], NoDecode] = ("fr", "en")
    """Language codes of `generated_description`, comma-separated."""

    extract_generated_max_chars: int = Field(default=1500, ge=100)
    """Maximum length of each generated value, in characters."""

    extract_max_input_chars: int = Field(default=200_000, ge=1000)
    """Budget of one project's `$documents` value, header lines included."""

    extract_output_dir: Path
    """Directory of the record files; outside the repository clone (INV-4)."""

    extract_max_projects_per_run: int = Field(default=50, ge=1)
    """Run cap: the most projects one run starts, whatever their outcome (AD-45)."""

    extract_max_file_bytes: int = Field(default=100 * 1024 * 1024, ge=1)
    """Cap on one document's bytes, zip entries included (AD-44)."""

    extract_max_unzipped_bytes: int = Field(default=200 * 1024 * 1024, ge=1)
    """Cap on the bytes written while unpacking one archive (AD-44)."""

    @field_validator("extract_document_types", mode="before")
    @classmethod
    def _split_types(cls, value: Any) -> Any:
        return _comma_list(value)

    @field_validator("extract_document_types")
    @classmethod
    def _check_types(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        return _unique(value)

    @field_validator("extract_generated_languages", mode="before")
    @classmethod
    def _split_languages(cls, value: Any) -> Any:
        value = _comma_list(value)
        if isinstance(value, tuple | list):
            return tuple(str(item).strip().lower() for item in value)
        return value

    @field_validator("extract_generated_languages")
    @classmethod
    def _check_languages(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        for code in value:
            if not LANGUAGE_CODE.match(code):
                raise ValueError(f"{code!r} is not a two- or three-letter language code")
        return _unique(value)


class LLMSettings(BaseSettings):
    """The ILaaS endpoint, as in CRISalid agents (`LLM_API_BASE`, `API_KEY`, `MODEL`)."""

    model_config = SettingsConfigDict(env_prefix="COA_", env_file=".env", extra="ignore")

    llm_api_base: str = Field(min_length=1)
    """OpenAI-compatible base URL of ILaaS."""

    llm_api_key: SecretStr
    """ILaaS key."""

    llm_model: str = Field(min_length=1)
    """Model name; code holds no model id."""

    llm_timeout_seconds: float = Field(default=300.0, gt=0)
    """Timeout of one HTTP call."""

    llm_http_retries: int = Field(default=2, ge=0)
    """Client retries on connection errors, 429 and 5xx."""

    llm_json_retries: int = Field(default=2, ge=0)
    """Extra calls when an answer holds no JSON object."""

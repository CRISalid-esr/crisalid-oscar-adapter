"""The prompt template and the configuration version (AD-39, AD-40).

The template is a Markdown file with stdlib `string.Template` placeholders. It, not code,
states what marks a passage as public (E04-REQ-14, INV-5).
"""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from string import Template
from typing import Final

from coa.extraction.hashing import sha256_of_json
from coa.extraction.response import RESPONSE_SCHEMA_VERSION, response_format
from coa.extraction.settings import ExtractionSettings, LLMSettings

DEFAULT_TEMPLATE: Final = Path(__file__).resolve().parent / "default_prompt.md"
"""The packaged default prompt template."""

REQUIRED_VARIABLES: Final = frozenset({"documents", "response_format"})
OPTIONAL_VARIABLES: Final = frozenset(
    {"generated_languages", "generated_max_chars", "project_name", "project_acronym"}
)
TEMPLATE_VARIABLES: Final = REQUIRED_VARIABLES | OPTIONAL_VARIABLES


class TemplateError(ValueError):
    """A prompt template that cannot be read, or names an unknown or lacks a required variable."""


@dataclass(frozen=True)
class ExtractionConfig:
    """The loaded template and everything the configuration version hashes."""

    template: Template
    prompt_version: str
    """SHA-256 of the template file bytes."""
    config_version: str
    model: str
    generated_languages: tuple[str, ...]
    generated_max_chars: int
    max_input_chars: int
    json_retries: int
    """Extra calls when an answer holds no JSON object; not part of the configuration version."""

    def render(self, documents: str, project_name: str, project_acronym: str | None) -> str:
        return self.template.substitute(
            self._values(documents, project_name, project_acronym or "")
        )

    def _values(self, documents: str, project_name: str, project_acronym: str) -> dict[str, str]:
        return {
            "documents": documents,
            "response_format": response_format(self.generated_languages, self.generated_max_chars),
            "generated_languages": ", ".join(self.generated_languages),
            "generated_max_chars": str(self.generated_max_chars),
            "project_name": project_name,
            "project_acronym": project_acronym,
        }


def config_version(
    prompt_version: str,
    model: str,
    generated_languages: tuple[str, ...],
    generated_max_chars: int,
    max_input_chars: int,
) -> str:
    """SHA-256 of the canonical JSON of what decides an extraction's result (AD-40)."""
    form: Mapping[str, object] = {
        "prompt_version": prompt_version,
        "model": model,
        "generated_languages": sorted(generated_languages),
        "generated_max_chars": generated_max_chars,
        "max_input_chars": max_input_chars,
        "response_schema_version": RESPONSE_SCHEMA_VERSION,
    }
    return sha256_of_json(dict(form))


def check_template(template: Template) -> None:
    """IF the template has an invalid placeholder, names an unknown variable or lacks a
    required one, THEN raise `TemplateError` naming the problem."""
    if not template.is_valid():
        raise TemplateError("prompt template has an invalid placeholder (write a literal $ as $$)")
    names = set(template.get_identifiers())
    unknown = sorted(names - TEMPLATE_VARIABLES)
    if unknown:
        raise TemplateError(
            "prompt template names unknown variables: " + ", ".join(f"${n}" for n in unknown)
        )
    missing = sorted(REQUIRED_VARIABLES - names)
    if missing:
        raise TemplateError(
            "prompt template lacks required variables: " + ", ".join(f"${n}" for n in missing)
        )


def load_config(settings: ExtractionSettings, llm_settings: LLMSettings) -> ExtractionConfig:
    """Read and check the template, then render it once with sample values."""
    model = llm_settings.llm_model
    path = settings.extract_prompt_template or DEFAULT_TEMPLATE
    try:
        raw = path.read_bytes()
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise TemplateError(f"cannot read prompt template {path}: {error}") from None
    template = Template(text)
    check_template(template)
    prompt_version = hashlib.sha256(raw).hexdigest()
    config = ExtractionConfig(
        template=template,
        prompt_version=prompt_version,
        config_version=config_version(
            prompt_version,
            model,
            settings.extract_generated_languages,
            settings.extract_generated_max_chars,
            settings.extract_max_input_chars,
        ),
        model=model,
        generated_languages=settings.extract_generated_languages,
        generated_max_chars=settings.extract_generated_max_chars,
        max_input_chars=settings.extract_max_input_chars,
        json_retries=llm_settings.llm_json_retries,
    )
    try:
        config.render("=== Document 1: sample.pdf (sample) ===\nsample", "Sample", "SMP")
    except (KeyError, ValueError) as error:
        raise TemplateError(f"prompt template does not render: {error}") from None
    return config

"""Settings, template check, prompt and configuration versions (AD-39, AD-40, E04-REQ-14)."""

import hashlib
import os
from pathlib import Path
from string import Template
from typing import Any

import pytest
from pydantic import ValidationError

from coa.extraction.config import (
    DEFAULT_TEMPLATE,
    TemplateError,
    check_template,
    config_version,
    load_config,
)
from coa.extraction.settings import ExtractionSettings, LLMSettings

NO_ENV_FILE: dict[str, Any] = {"_env_file": None}


def _settings(**overrides: Any) -> ExtractionSettings:
    values: dict[str, Any] = {
        "target_database_url": "postgresql+psycopg://u:p@localhost/db",
        "source_system": "oscar-test",
        "oscar_document_root": "/tmp",
        "extract_document_types": "25",
        "extract_output_dir": "/tmp/out",
    }
    return ExtractionSettings(**(NO_ENV_FILE | values | overrides))


def _llm(**overrides: Any) -> LLMSettings:
    values: dict[str, Any] = {
        "llm_api_base": "http://ilaas.invalid/v1",
        "llm_api_key": "test-key",
        "llm_model": "test-model",
    }
    return LLMSettings(**(NO_ENV_FILE | values | overrides))


@pytest.fixture(autouse=True)
def _no_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    for name in list(os.environ):
        if name.startswith("COA_"):
            monkeypatch.delenv(name)


def test_settings_defaults_and_comma_lists() -> None:
    settings = _settings(extract_document_types=" 25, 3 ,", extract_generated_languages="FR, en")
    assert settings.extract_document_types == ("25", "3")
    assert settings.extract_generated_languages == ("fr", "en")
    assert _settings().extract_generated_languages == ("fr", "en")
    assert _settings().extract_generated_max_chars == 1500
    assert _settings().extract_max_input_chars == 200_000
    assert _settings().extract_prompt_template is None


def test_comma_lists_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COA_EXTRACT_DOCUMENT_TYPES", "25,7")
    monkeypatch.setenv("COA_EXTRACT_GENERATED_LANGUAGES", "fr,en,oci")
    values: dict[str, Any] = {
        "target_database_url": "x",
        "source_system": "s",
        "oscar_document_root": Path("/tmp"),
        "extract_output_dir": Path("/tmp/out"),
    }
    settings = ExtractionSettings(**(NO_ENV_FILE | values))
    assert settings.extract_document_types == ("25", "7")
    assert settings.extract_generated_languages == ("fr", "en", "oci")


@pytest.mark.parametrize(
    "overrides",
    [
        {"extract_document_types": ""},
        {"extract_document_types": "25,25"},
        {"extract_generated_languages": "fr,english"},
        {"extract_generated_languages": ""},
        {"extract_generated_max_chars": 99},
        {"extract_max_input_chars": 999},
        {"source_system": ""},
        {"oscar_document_root": "/nonexistent/oscar-documents"},
    ],
)
def test_invalid_settings(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        _settings(**overrides)


def test_llm_settings_defaults() -> None:
    llm = _llm()
    assert (llm.llm_timeout_seconds, llm.llm_http_retries, llm.llm_json_retries) == (300.0, 2, 2)
    assert "test-key" not in repr(llm)


def test_default_template_is_valid_and_states_the_public_rule() -> None:
    config = load_config(_settings(), _llm())
    assert config.prompt_version == hashlib.sha256(DEFAULT_TEMPLATE.read_bytes()).hexdigest()
    text = DEFAULT_TEMPLATE.read_text(encoding="utf-8")
    assert "What marks a passage as public" in text
    prompt = config.render("=== Document 1: a.pdf ===\nbody", "Projet", None)
    assert "=== Document 1: a.pdf ===\nbody" in prompt
    assert '"generated_description": {"fr"' in prompt
    assert "- Acronym: \n" in prompt


@pytest.mark.parametrize(
    ("template", "named"),
    [
        ("$documents $response_format $unknown", "$unknown"),
        ("$documents ${other} $response_format", "$other"),
        ("$response_format only", "$documents"),
        ("$documents only", "$response_format"),
    ],
)
def test_template_problems_are_named(template: str, named: str) -> None:
    with pytest.raises(TemplateError, match=f"\\{named}"):
        check_template(Template(template))


def test_invalid_placeholder_is_refused() -> None:
    with pytest.raises(TemplateError, match="invalid placeholder"):
        check_template(Template("$documents $response_format costs 5$"))


def test_literal_dollar_is_accepted(tmp_path: Path) -> None:
    path = tmp_path / "prompt.md"
    path.write_text("Costs 5$$. $documents $response_format", encoding="utf-8")
    config = load_config(_settings(extract_prompt_template=path), _llm())
    assert config.render("D", "N", "A").startswith("Costs 5$. D {")


def test_unreadable_template(tmp_path: Path) -> None:
    with pytest.raises(TemplateError, match="cannot read prompt template"):
        load_config(_settings(extract_prompt_template=tmp_path / "missing.md"), _llm())


def test_config_version_covers_each_input(tmp_path: Path) -> None:
    base = config_version("p" * 64, "m", ("fr", "en"), 1500, 200_000)
    assert len(base) == 64
    assert config_version("p" * 64, "m", ("en", "fr"), 1500, 200_000) == base
    for changed in [
        config_version("q" * 64, "m", ("fr", "en"), 1500, 200_000),
        config_version("p" * 64, "other", ("fr", "en"), 1500, 200_000),
        config_version("p" * 64, "m", ("fr",), 1500, 200_000),
        config_version("p" * 64, "m", ("fr", "en"), 1000, 200_000),
        config_version("p" * 64, "m", ("fr", "en"), 1500, 100_000),
    ]:
        assert changed != base

    path = tmp_path / "prompt.md"
    path.write_text("$documents $response_format", encoding="utf-8")
    one = load_config(_settings(extract_prompt_template=path), _llm())
    path.write_text("Changed. $documents $response_format", encoding="utf-8")
    two = load_config(_settings(extract_prompt_template=path), _llm())
    assert one.config_version != two.config_version
    assert one.config_version == config_version(
        one.prompt_version, "test-model", ("fr", "en"), 1500, 200_000
    )
    retries = load_config(_settings(extract_prompt_template=path), _llm(llm_json_retries=5))
    assert retries.config_version == two.config_version

"""Normalisation, validation, rejection reasons and the generated cut (AD-43)."""

import pytest

from coa.extraction.response import (
    ResponseRejected,
    cut,
    normalise,
    response_format,
    validate_response,
)

LANGUAGES = ("fr", "en")
SECRET = "Texte secret du document"


def _valid(**changes: object) -> dict[str, object]:
    data: dict[str, object] = {
        "public_description": {"fr": "Résumé public.", "en": "Public summary."},
        "internal_description": {"fr": "Résumé interne."},
        "generated_description": {"fr": "Synthèse.", "en": "Summary."},
    }
    return data | changes


def test_normalise_keys_and_values() -> None:
    data = {
        "public_description": {" FR ": "  Texte  ", "EN": "   "},
        "generated_description": {"Fr": "x", "en": 3},
        "other": "kept",
    }
    assert normalise(data) == {
        "public_description": {"fr": "Texte"},
        "generated_description": {"fr": "x", "en": 3},
        "other": "kept",
    }


def test_valid_answer() -> None:
    valid = validate_response(_valid(), LANGUAGES, 1500)
    assert valid.response.public_description == {"fr": "Résumé public.", "en": "Public summary."}
    assert valid.response.internal_description == {"fr": "Résumé interne."}
    assert valid.response.generated_description == {"fr": "Synthèse.", "en": "Summary."}
    assert valid.truncated_generated == ()


def test_absent_or_empty_copied_variants_become_empty_maps() -> None:
    data = {"public_description": {"fr": "  "}, "generated_description": {"fr": "a", "en": "b"}}
    valid = validate_response(data, LANGUAGES, 1500)
    assert valid.response.public_description == {}
    assert valid.response.internal_description == {}


def _reason(data: dict[str, object]) -> str:
    with pytest.raises(ResponseRejected) as caught:
        validate_response(data, LANGUAGES, 1500)
    reason = str(caught.value)
    assert SECRET not in reason
    assert "secret" not in reason.lower()
    return reason


def test_missing_generated_language_is_rejected() -> None:
    reason = _reason(_valid(generated_description={"fr": SECRET}))
    assert reason == "generated_description: missing configured languages en"


def test_other_generated_language_is_rejected_without_naming_it() -> None:
    data = _valid(generated_description={"fr": "a", "en": "b", "de": SECRET, "es": SECRET})
    assert _reason(data) == "generated_description: 2 other language(s)"


def test_missing_generated_description_is_rejected() -> None:
    data = _valid()
    del data["generated_description"]
    assert _reason(data) == "generated_description: missing"


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (
            {"public_description": {"english": SECRET}},
            "public_description: string_pattern_mismatch",
        ),
        ({"internal_description": {"fr": 12}}, "internal_description: string_type"),
        ({"public_description": SECRET}, "public_description: dict_type"),
        ({SECRET: {"fr": SECRET}}, "(extra field): extra_forbidden"),
    ],
)
def test_schema_failures_name_field_and_type_only(change: dict[str, object], expected: str) -> None:
    assert _reason(_valid(**change)) == expected


def test_cut_after_last_sentence_end_within_limit() -> None:
    text = "Première phrase. Deuxième phrase! Troisième phrase qui dépasse la limite."
    limit = text.index("Troisième") + 5
    assert cut(text, limit) == "Première phrase. Deuxième phrase!"


def test_cut_handles_ellipsis_and_question_mark() -> None:
    assert cut("Un… deux? trois quatre cinq", 12) == "Un… deux?"
    assert cut("Un… deux trois quatre cinq", 12) == "Un…"


def test_cut_at_limit_without_sentence_end() -> None:
    assert cut("a" * 200, 150) == "a" * 150
    assert cut("No end here. but a period without space after.x", 10) == "No end her"


def test_cut_leaves_short_text() -> None:
    assert cut("Short.", 100) == "Short."


def test_over_long_generated_value_is_cut_and_listed() -> None:
    long_en = ("This sentence has some words. " * 10).strip()
    valid = validate_response(
        _valid(generated_description={"fr": "Court.", "en": long_en}), LANGUAGES, 100
    )
    en = valid.response.generated_description["en"]
    assert len(en) <= 100
    assert en.endswith(".")
    assert long_en.startswith(en)
    assert valid.response.generated_description["fr"] == "Court."
    assert valid.truncated_generated == ("en",)


def test_response_format_lists_configured_languages() -> None:
    skeleton = response_format(("fr", "en"), 1500)
    assert '"fr": "<summary in fr, at most 1500 characters>"' in skeleton
    assert '"public_description"' in skeleton
    assert '"internal_description"' in skeleton

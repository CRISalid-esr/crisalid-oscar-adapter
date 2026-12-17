"""Validation and normalisation of the model's answer (AD-43).

A rejection reason never holds an input value from the answer: it names schema fields and
Pydantic error types only, so no document text reaches the database or the logs.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Annotated, Any, Final

from pydantic import BaseModel, ConfigDict, StringConstraints, ValidationError

RESPONSE_SCHEMA_VERSION: Final = 1
"""Version of `ExtractionResponse`; part of the configuration version (AD-40)."""

DESCRIPTION_FIELDS: Final = ("public_description", "internal_description", "generated_description")

LanguageCode = Annotated[str, StringConstraints(pattern=r"^[a-z]{2,3}$")]
LanguageMap = dict[LanguageCode, str]

_SENTENCE_END = re.compile(r"[.!?…](?=\s)")


class ExtractionResponse(BaseModel):
    """The answer: three maps from language code to text."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    public_description: LanguageMap = {}
    internal_description: LanguageMap = {}
    generated_description: LanguageMap


class ResponseRejected(ValueError):
    """An answer that fails validation; the message is the reason, free of answer values."""


@dataclass(frozen=True)
class ValidResponse:
    response: ExtractionResponse
    truncated_generated: tuple[str, ...]
    """Configured languages whose generated value was cut, in configuration order."""


def normalise(data: dict[str, Any]) -> dict[str, Any]:
    """Lowercase and strip language keys, strip values, drop empty values.

    Only string values of the three description maps change; anything else is left for
    validation to refuse.
    """
    result = dict(data)
    for field in DESCRIPTION_FIELDS:
        value = data.get(field)
        if not isinstance(value, dict):
            continue
        cleaned: dict[str, Any] = {}
        for key, text in value.items():
            if isinstance(text, str):
                text = text.strip()
                if not text:
                    continue
            cleaned[str(key).strip().lower()] = text
        result[field] = cleaned
    return result


def cut(text: str, limit: int) -> str:
    """Cut `text` after the last sentence end within `limit`, else at `limit`; no ellipsis.

    A sentence end is `.`, `!`, `?` or `…` followed by whitespace.
    """
    if len(text) <= limit:
        return text
    ends = [m for m in _SENTENCE_END.finditer(text) if m.start() < limit]
    if ends:
        return text[: ends[-1].end()].rstrip()
    return text[:limit]


def _reason(error: ValidationError) -> str:
    parts: list[str] = []
    for item in error.errors(include_input=False):
        loc = item["loc"]
        field = (
            str(loc[0]) if loc and loc[0] in ExtractionResponse.model_fields else "(extra field)"
        )
        part = f"{field}: {item['type']}"
        if part not in parts:
            parts.append(part)
    return "; ".join(parts)


def validate_response(
    data: dict[str, Any], languages: Sequence[str], max_chars: int
) -> ValidResponse:
    """Normalise, validate, check the generated languages and cut over-long generated values.

    IF the answer fails, THEN `ResponseRejected` is raised with a reason holding no answer
    value.
    """
    try:
        response = ExtractionResponse.model_validate(normalise(data))
    except ValidationError as error:
        raise ResponseRejected(_reason(error)) from None

    generated = response.generated_description
    missing = [code for code in languages if code not in generated]
    extra = len(set(generated) - set(languages))
    if missing or extra:
        problems: list[str] = []
        if missing:
            problems.append(f"missing configured languages {', '.join(missing)}")
        if extra:
            problems.append(f"{extra} other language(s)")
        raise ResponseRejected(f"generated_description: {'; '.join(problems)}")

    truncated = tuple(code for code in languages if len(generated[code]) > max_chars)
    if truncated:
        cut_values = {code: cut(text, max_chars) for code, text in generated.items()}
        response = response.model_copy(update={"generated_description": cut_values})
    return ValidResponse(response, truncated)


def response_format(languages: Sequence[str], max_chars: int) -> str:
    """The JSON skeleton of the answer, for the template's `$response_format`."""
    copied = '{"<language code>": "<text copied word for word>"}'
    generated = ", ".join(
        f'"{code}": "<summary in {code}, at most {max_chars} characters>"' for code in languages
    )
    return (
        "{\n"
        f'  "public_description": {copied},\n'
        f'  "internal_description": {copied},\n'
        f'  "generated_description": {{{generated}}}\n'
        "}"
    )

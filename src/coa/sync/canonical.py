"""Canonical form and fingerprint of a record (AD-22).

The canonical form is the one source of both the target row values and the fingerprint.
"""

import hashlib
import json
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from pydantic import BaseModel

__all__ = ["canonical_form", "fingerprint", "fingerprint_of_form"]


def _normalise(value: Any) -> Any:
    """Plain Python values: enums to their value, datetimes to UTC, tuples to lists."""
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise ValueError(f"naive datetime in a record: {value.isoformat()}")
        return value.astimezone(UTC)
    if isinstance(value, dict):
        return {key: _normalise(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [_normalise(item) for item in value]
    return value


def canonical_form(record: BaseModel) -> dict[str, Any]:
    """The values `coa.sync` writes for `record`.

    Starts from `record.model_dump(mode="python")`; converts every datetime to UTC, every
    enum to its value and every tuple to a list; sorts `identifiers` by `(type, value)` and
    `subjects` by `(scheme, code or "", label)`.
    """
    form: dict[str, Any] = _normalise(record.model_dump(mode="python"))
    if "identifiers" in form:
        form["identifiers"] = sorted(form["identifiers"], key=lambda i: (i["type"], i["value"]))
    if "subjects" in form:
        form["subjects"] = sorted(
            form["subjects"], key=lambda s: (s["scheme"], s["code"] or "", s["label"])
        )
    return form


def _json_default(value: Any) -> str:
    if isinstance(value, date):  # datetime included
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f"no canonical JSON form for {type(value).__name__}")


def fingerprint_of_form(form: dict[str, Any]) -> str:
    """Lowercase hex SHA-256 of `form` as compact, key-sorted UTF-8 JSON."""
    serialized = json.dumps(
        form,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=_json_default,
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def fingerprint(record: BaseModel) -> str:
    """Lowercase hex SHA-256 of the canonical form of `record`."""
    return fingerprint_of_form(canonical_form(record))

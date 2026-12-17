"""SHA-256 of canonical JSON, for the configuration version and the work key (AD-40).

Same form as AD-22 fingerprints (compact, key-sorted UTF-8 JSON), kept here because
`coa.extraction` depends only on `coa.target` and `coa.oscar` (spine module table).
"""

import hashlib
import json
from typing import Any


def sha256_of_json(value: dict[str, Any]) -> str:
    """Lowercase hex SHA-256 of `value` as compact, key-sorted UTF-8 JSON."""
    serialized = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()

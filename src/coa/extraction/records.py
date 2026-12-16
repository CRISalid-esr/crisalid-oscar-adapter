"""One JSON record file per project, written atomically before the database (AD-47).

The top-level fields describe the extraction whose values the project's columns hold, or the
latest attempt when none was ever written. A later `rejected` or `no_text` attempt goes to
`last_attempt` only. The file holds no document text, apart from what the answer copies
(`llm_output`, `result`).
"""

import json
import os
import tempfile
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, Final, Literal
from uuid import UUID

from coa.extraction.documents import Document

RECORD_FORMAT: Final = 1

type AttemptStatus = Literal["written", "rejected", "no_text"]


def record_path(output_dir: Path, source_system: str, project_key: str) -> Path:
    """`<output_dir>/<source_system>/<project_key with ':' replaced by '_'>.json`."""
    return output_dir / source_system / f"{project_key.replace(':', '_')}.json"


def build_attempt(
    *,
    source_system: str,
    project_key: str,
    project_name: str,
    status: AttemptStatus,
    reason: str | None,
    run_id: UUID,
    extracted_at: datetime,
    model: str,
    prompt_version: str,
    config_version: str,
    work_key: str,
    documents: Sequence[Document],
    llm_output: str | None,
    result: dict[str, dict[str, str]] | None,
    truncated_generated: Sequence[str],
) -> dict[str, Any]:
    """One attempt in the record file shape, without `last_attempt`."""
    return {
        "format": RECORD_FORMAT,
        "source_system": source_system,
        "project_key": project_key,
        "project_name": project_name,
        "status": status,
        "reason": reason,
        "run_id": str(run_id),
        "extracted_at": extracted_at.isoformat().replace("+00:00", "Z"),
        "model": model,
        "prompt_version": prompt_version,
        "config_version": config_version,
        "work_key": work_key,
        "documents": [document.trace() for document in documents],
        "llm_output": llm_output,
        "result": result,
        "truncated_generated": list(truncated_generated),
    }


def _existing(path: Path) -> tuple[dict[str, Any] | None, bool]:
    """The existing file's content, and whether a file existed that did not parse.

    Any other `OSError` propagates, so the run fails before the database write (AD-47).
    """
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, False
    except UnicodeDecodeError, json.JSONDecodeError:
        return None, True
    return (content, False) if isinstance(content, dict) else (None, True)


def record_content(path: Path, attempt: dict[str, Any], log: Any) -> dict[str, Any]:
    """The whole file for `attempt`: it alone, or the kept written trace with `last_attempt`."""
    if attempt["status"] != "written":
        existing, unparsed = _existing(path)
        if unparsed:
            log.warning("record file replaced", reason="existing file does not parse")
        if existing is not None and existing.get("status") == "written":
            return existing | {"last_attempt": attempt}
    return attempt | {"last_attempt": None}


def write_record(path: Path, attempt: dict[str, Any], log: Any) -> None:
    """Write to a temporary file in the same directory, then rename it over `path`.

    IF any step fails, THEN the error propagates and `path` is unchanged.
    """
    content = record_content(path, attempt, log)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(content, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise

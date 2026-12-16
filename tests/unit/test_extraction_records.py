"""Record file content, keep-trace rule and atomic write (AD-47)."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from coa.extraction.documents import Document
from coa.extraction.records import build_attempt, record_path, write_record

DOCUMENT_TEXT = "Contenu confidentiel du document"


class Log:
    def __init__(self) -> None:
        self.warnings: list[tuple[str, dict[str, Any]]] = []

    def warning(self, event: str, **kw: Any) -> None:
        self.warnings.append((event, kw))


def _attempt(status: str, **changes: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "source_system": "oscar-test",
        "project_key": "oscar:project:1",
        "project_name": "Alpha",
        "status": status,
        "reason": None if status == "written" else "some reason",
        "run_id": uuid4(),
        "extracted_at": datetime(2026, 12, 16, 2, 0, tzinfo=UTC),
        "model": "test-model",
        "prompt_version": "p" * 64,
        "config_version": "c" * 64,
        "work_key": "w" * 64,
        "documents": [
            Document("oscar:contractdocument:1", "a.pdf", "Dossier", "read", DOCUMENT_TEXT, 10)
        ],
        "llm_output": "{}" if status != "no_text" else None,
        "result": {
            "public_description": {},
            "internal_description": {},
            "generated_description": {"fr": "x"},
        }
        if status == "written"
        else None,
        "truncated_generated": (),
    }
    return build_attempt(**(values | changes))


def _read(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def test_record_path() -> None:
    path = record_path(Path("/out"), "oscar-test", "oscar:activity:12")
    assert path == Path("/out/oscar-test/oscar_activity_12.json")


def test_written_file_shape_without_document_text(tmp_path: Path) -> None:
    path = record_path(tmp_path, "oscar-test", "oscar:project:1")
    write_record(path, _attempt("written", truncated_generated=("en",)), Log())
    data = _read(path)
    assert data["format"] == 1
    assert data["status"] == "written"
    assert data["extracted_at"] == "2026-12-16T02:00:00Z"
    assert data["truncated_generated"] == ["en"]
    assert data["last_attempt"] is None
    assert data["documents"] == [
        {
            "file_version_key": "oscar:contractdocument:1",
            "file_name": "a.pdf",
            "entry": None,
            "type_label": "Dossier",
            "status": "read",
            "chars": len(DOCUMENT_TEXT),
            "chars_sent": 10,
        }
    ]
    assert DOCUMENT_TEXT not in path.read_text(encoding="utf-8")
    assert [p.name for p in path.parent.iterdir()] == [path.name]


@pytest.mark.parametrize("status", ["rejected", "no_text"])
def test_failed_attempt_keeps_written_trace(tmp_path: Path, status: str) -> None:
    path = tmp_path / "p.json"
    written = _attempt("written")
    write_record(path, written, Log())
    later = _attempt(status)
    write_record(path, later, Log())
    data = _read(path)
    assert {k: v for k, v in data.items() if k != "last_attempt"} == json.loads(json.dumps(written))
    assert data["last_attempt"] == json.loads(json.dumps(later))
    assert "last_attempt" not in data["last_attempt"]


def test_failed_attempt_without_written_trace_replaces_file(tmp_path: Path) -> None:
    path = tmp_path / "p.json"
    write_record(path, _attempt("no_text"), Log())
    second = _attempt("rejected")
    write_record(path, second, Log())
    data = _read(path)
    assert data["status"] == "rejected"
    assert data["run_id"] == second["run_id"]
    assert data["last_attempt"] is None


def test_written_attempt_replaces_whole_file(tmp_path: Path) -> None:
    path = tmp_path / "p.json"
    write_record(path, _attempt("written"), Log())
    write_record(path, _attempt("rejected"), Log())
    newer = _attempt("written")
    write_record(path, newer, Log())
    data = _read(path)
    assert data["run_id"] == newer["run_id"]
    assert data["last_attempt"] is None


def test_unparsable_file_is_replaced_with_warning(tmp_path: Path) -> None:
    path = tmp_path / "p.json"
    path.write_text("{not json", encoding="utf-8")
    log = Log()
    write_record(path, _attempt("rejected"), log)
    assert _read(path)["status"] == "rejected"
    assert log.warnings == [("record file replaced", {"reason": "existing file does not parse"})]


def test_failed_write_leaves_file_and_no_temporary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "p.json"
    write_record(path, _attempt("written"), Log())
    before = path.read_bytes()

    def broken(*args: Any, **kwargs: Any) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", broken)
    with pytest.raises(OSError, match="disk full"):
        write_record(path, _attempt("written"), Log())
    assert path.read_bytes() == before
    assert [p.name for p in tmp_path.iterdir()] == ["p.json"]


def test_unreadable_existing_file_propagates_and_keeps_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "p.json"
    write_record(path, _attempt("written"), Log())
    before = path.read_bytes()
    original = Path.read_text

    def refuse(self: Path, *args: Any, **kwargs: Any) -> str:
        if self == path:
            raise PermissionError("denied")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", refuse)
    with pytest.raises(PermissionError, match="denied"):
        write_record(path, _attempt("rejected"), Log())
    assert path.read_bytes() == before
    assert [p.name for p in tmp_path.iterdir()] == ["p.json"]

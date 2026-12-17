"""`coa extract generate` end to end, with a scripted model and synthetic documents.

No test calls ILaaS or reads a real Oscar file (INV-4): `build_chat_model` is replaced by a
`ScriptedChatModel`, documents are built in code under a temporary document root, and each
test runs in a temporary directory, so a developer `.env` is never read. Every run's stdout
is checked to be JSON lines sharing one `run_id` (E02-REQ-24).
"""

import hashlib
import json
import os
import tempfile
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from langchain_core.exceptions import (
    ModelConnectionError,
    ModelInvalidRequestError,
    ModelNotFoundError,
    ModelTimeoutError,
)
from sqlalchemy import URL, Engine, text
from typer.testing import CliRunner

import coa.extraction.llm
from coa import cli
from coa.extraction.config import DEFAULT_TEMPLATE
from coa.sync import apply_plan, plan_refresh
from coa.target.tables import EXTRACTION_COLUMNS, project
from tests import documents as docs
from tests.conftest import TargetDatabase
from tests.extraction_db import (
    add_file,
    add_funding,
    add_project,
    attempts,
    project_row,
    soft_delete_project,
)
from tests.fake_llm import ScriptedChatModel, scripted
from tests.snapshots import two_tree_snapshot

SYSTEM = "oscar-test"
UNREACHABLE = "postgresql+psycopg://nobody:none@127.0.0.1:1/none"
MODEL = "test-model"
SECRET = "SECRET-ANSWER-TEXT"


def answer(
    public: dict[str, str] | None = None,
    internal: dict[str, str] | None = None,
    generated: dict[str, str] | None = None,
) -> str:
    return json.dumps(
        {
            "public_description": public if public is not None else {},
            "internal_description": internal if internal is not None else {},
            "generated_description": generated
            if generated is not None
            else {"fr": "Synthèse du projet.", "en": "Project summary."},
        },
        ensure_ascii=False,
    )


@dataclass
class Env:
    target: TargetDatabase
    root: Path
    output: Path
    monkeypatch: pytest.MonkeyPatch
    model: ScriptedChatModel | None = None

    def engine(self) -> Engine:
        return self.target.owner_engine()

    def seed(self, *steps: Any) -> None:
        engine = self.engine()
        with engine.begin() as conn:
            for step in steps:
                step(conn)
        engine.dispose()

    def document(self, path: str, data: bytes) -> str:
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return path

    def script(self, *responses: str | Exception, on_call: Any = None) -> ScriptedChatModel:
        model = scripted(*responses)
        model.on_call = on_call
        self.model = model
        return model

    def run(self, *args: str) -> tuple[int, str, uuid.UUID]:
        """Run `coa extract generate`; check every stdout line is JSON with one `run_id`."""
        result = CliRunner().invoke(cli.app, ["extract", "generate", *args])
        lines = result.stdout.splitlines()
        assert lines, result.output
        events = [json.loads(line) for line in lines]
        assert all(isinstance(event, dict) for event in events)
        run_ids = {event["run_id"] for event in events}
        assert len(run_ids) == 1, run_ids
        return result.exit_code, result.output, uuid.UUID(run_ids.pop())

    def project(self, key: str) -> Any:
        engine = self.engine()
        row = project_row(engine, SYSTEM, key)
        engine.dispose()
        return row

    def attempts(self, key: str | None = None) -> list[Any]:
        engine = self.engine()
        rows = attempts(engine, key)
        engine.dispose()
        return rows

    def runs(self) -> list[Any]:
        engine = self.engine()
        with engine.connect() as conn:
            rows = list(conn.execute(text("select * from coa_internal.run order by started_at")))
        engine.dispose()
        return rows

    def run_row(self, run_id: uuid.UUID) -> Any:
        (row,) = [r for r in self.runs() if r.id == run_id]
        return row

    def record(self, key: str) -> dict[str, Any]:
        path = self.output / SYSTEM / f"{key.replace(':', '_')}.json"
        data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        return data


def _url(url: URL) -> str:
    return url.render_as_string(hide_password=False)


@pytest.fixture
def env(
    target_db: TargetDatabase, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[Env]:
    target_db.upgrade()
    work = tmp_path / "work"
    root = tmp_path / "oscar-documents"
    output = tmp_path / "records"
    work.mkdir()
    root.mkdir()
    monkeypatch.chdir(work)
    for name in list(os.environ):
        if name.startswith("COA_"):
            monkeypatch.delenv(name)
    monkeypatch.setenv("COA_TARGET_DATABASE_URL", _url(target_db.owner_url))
    monkeypatch.setenv("COA_SOURCE_SYSTEM", SYSTEM)
    monkeypatch.setenv("COA_OSCAR_DOCUMENT_ROOT", str(root))
    monkeypatch.setenv("COA_EXTRACT_DOCUMENT_TYPES", "25")
    monkeypatch.setenv("COA_EXTRACT_OUTPUT_DIR", str(output))
    monkeypatch.setenv("COA_LLM_API_BASE", "http://ilaas.invalid/v1")
    monkeypatch.setenv("COA_LLM_API_KEY", "test-key")
    monkeypatch.setenv("COA_LLM_MODEL", MODEL)
    environment = Env(target_db, root, output, monkeypatch)

    def build(settings: Any) -> ScriptedChatModel:
        if environment.model is None:
            environment.model = scripted()  # any call fails the test
        return environment.model

    monkeypatch.setattr(coa.extraction.llm, "build_chat_model", build)
    yield environment


def _alpha(env: Env) -> None:
    """Project Alpha with a PDF, a DOCX and an XLSX of type 25, all with a wrong MIME type."""
    env.document("2026/dossier.pdf", docs.pdf("Alpha PDF dossier text"))
    env.document("2026/annexe.docx", docs.docx("Alpha DOCX annex text"))
    env.document("2026/budget.xlsx", docs.xlsx("Alpha XLSX sheet text"))
    env.seed(
        lambda c: add_project(c, SYSTEM, "oscar:project:1", "Alpha"),
        lambda c: add_funding(c, SYSTEM, "oscar:activity:1", "oscar:project:1"),
        lambda c: add_file(
            c,
            SYSTEM,
            "oscar:contractdocument:1",
            "oscar:activity:1",
            "2026/dossier.pdf",
            mime_type="image/png",
            uploaded_at=datetime(2026, 3, 1, tzinfo=UTC),
        ),
        lambda c: add_file(
            c,
            SYSTEM,
            "oscar:contractdocument:2",
            "oscar:activity:1",
            "2026/annexe.docx",
            mime_type="application/pdf",
            uploaded_at=datetime(2026, 2, 1, tzinfo=UTC),
        ),
        lambda c: add_file(
            c,
            SYSTEM,
            "oscar:contractdocument:3",
            "oscar:activity:1",
            "2026/budget.xlsx",
            mime_type="text/plain",
        ),
    )


ALPHA = "oscar:project:1"
FULL_ANSWER = answer(
    public={"fr": "Résumé public.", "en": "Public abstract."},
    internal={"fr": "Résumé interne."},
    generated={"fr": "Synthèse générée.", "en": "Generated summary."},
)


# Verify, E04-REQ-03, -04, -08 to -11, -13, -16 to -19, AD-44, AD-47, AD-48, AD-24
def test_extracts_three_formats_then_skips_unchanged_project(env: Env) -> None:
    _alpha(env)
    before = env.project(ALPHA)
    model = env.script(FULL_ANSWER)

    code, output, run_id = env.run()
    assert code == 0, output

    # One call; $documents holds three headed texts, newest upload first.
    (prompt,) = model.prompts()
    assert len(model.calls) == 1
    assert "=== Document 1: dossier.pdf (Dossier déposé) ===\nAlpha PDF dossier text" in prompt
    assert "=== Document 2: annexe.docx (Dossier déposé) ===\nAlpha DOCX annex text" in prompt
    assert "=== Document 3: budget.xlsx (Dossier déposé) ===\n" in prompt
    assert "Alpha XLSX sheet text" in prompt
    assert "- Project: Alpha" in prompt

    row = env.project(ALPHA)
    assert row.public_description == {"fr": "Résumé public.", "en": "Public abstract."}
    assert row.internal_description == {"fr": "Résumé interne."}
    assert row.generated_description == {"fr": "Synthèse générée.", "en": "Generated summary."}
    assert row.extraction_source_keys == [
        "oscar:contractdocument:1",
        "oscar:contractdocument:2",
        "oscar:contractdocument:3",
    ]
    assert row.extraction_model == MODEL
    assert (
        row.extraction_prompt_version == hashlib.sha256(DEFAULT_TEMPLATE.read_bytes()).hexdigest()
    )
    assert row.extracted_at is not None
    assert row.updated_at > before.updated_at
    assert row.description == before.description == "Oscar description"  # E04-REQ-18
    assert row.fingerprint == before.fingerprint

    (attempt,) = env.attempts()
    assert attempt.status == "written"
    assert attempt.reason is None
    assert attempt.run_id == run_id
    assert attempt.project_key == ALPHA
    assert attempt.file_version_keys == row.extraction_source_keys
    assert len(attempt.work_key) == 64
    assert len(attempt.config_version) == 64
    assert attempt.retried is False

    record = env.record(ALPHA)
    assert record["status"] == "written"
    assert record["project_name"] == "Alpha"
    assert record["run_id"] == str(run_id)
    assert record["work_key"] == attempt.work_key
    assert record["config_version"] == attempt.config_version
    assert record["model"] == MODEL
    assert record["llm_output"] == FULL_ANSWER
    assert record["result"] == {
        "public_description": row.public_description,
        "internal_description": row.internal_description,
        "generated_description": row.generated_description,
    }
    assert record["truncated_generated"] == []
    assert record["last_attempt"] is None
    assert [d["status"] for d in record["documents"]] == ["read", "read", "read"]
    assert all(d["chars_sent"] == d["chars"] > 0 for d in record["documents"])
    assert datetime.fromisoformat(record["extracted_at"]) == row.extracted_at
    assert "Alpha PDF dossier text" not in json.dumps(record)

    run = env.run_row(run_id)
    assert (run.command, run.status, run.institution, run.source_system) == (
        "extract generate",
        "succeeded",
        None,
        SYSTEM,
    )
    assert run.ended_at is not None
    assert run.error is None

    # Second run: nothing changed, so no model call.
    model = env.script()
    code, output, second = env.run()
    assert code == 0, output
    assert model.calls == []
    assert len(env.attempts()) == 1
    assert env.project(ALPHA) == row
    assert env.run_row(second).status == "succeeded"


# E04-REQ-01, E04-REQ-02, AD-40: types, liveness and source system
def test_reads_only_live_files_of_configured_types(env: Env) -> None:
    env.document("a/live.pdf", docs.pdf("Live type 25 text"))
    env.document("a/other.pdf", docs.pdf("Type 3 text"))
    env.document("a/deleted.docx", docs.docx("Deleted file text"))
    env.document("b/file.pdf", docs.pdf("Deleted project text"))
    env.document("c/file.pdf", docs.pdf("Deleted funding text"))
    env.document("d/file.pdf", docs.pdf("Other system text"))
    env.seed(
        lambda c: add_project(c, SYSTEM, "oscar:project:1", "Alpha"),
        lambda c: add_funding(c, SYSTEM, "oscar:activity:1", "oscar:project:1"),
        lambda c: add_file(c, SYSTEM, "oscar:contractdocument:1", "oscar:activity:1", "a/live.pdf"),
        lambda c: add_file(
            c, SYSTEM, "oscar:contractdocument:2", "oscar:activity:1", "a/other.pdf", type_id="3"
        ),
        lambda c: add_file(
            c,
            SYSTEM,
            "oscar:contractdocument:3",
            "oscar:activity:1",
            "a/deleted.docx",
            deleted=True,
        ),
        lambda c: add_project(c, SYSTEM, "oscar:project:2", "Beta", deleted=True),
        lambda c: add_funding(c, SYSTEM, "oscar:activity:2", "oscar:project:2"),
        lambda c: add_file(c, SYSTEM, "oscar:contractdocument:4", "oscar:activity:2", "b/file.pdf"),
        lambda c: add_project(c, SYSTEM, "oscar:project:3", "Gamma"),
        lambda c: add_funding(c, SYSTEM, "oscar:activity:3", "oscar:project:3", deleted=True),
        lambda c: add_file(c, SYSTEM, "oscar:contractdocument:5", "oscar:activity:3", "c/file.pdf"),
        lambda c: add_project(c, "oscar-other", "oscar:project:4", "Delta"),
        lambda c: add_funding(c, "oscar-other", "oscar:activity:4", "oscar:project:4"),
        lambda c: add_file(
            c, "oscar-other", "oscar:contractdocument:6", "oscar:activity:4", "d/file.pdf"
        ),
    )
    model = env.script(answer())

    code, output, _ = env.run()
    assert code == 0, output
    (prompt,) = model.prompts()
    assert "Live type 25 text" in prompt
    for absent in ("Type 3", "Deleted", "Other system"):
        assert absent not in prompt
    assert prompt.count("=== Document") == 1
    assert [a.project_key for a in env.attempts()] == ["oscar:project:1"]
    assert env.project("oscar:project:1").extraction_source_keys == ["oscar:contractdocument:1"]


# E04-REQ-26: nothing copied
def test_answer_without_copied_values_writes_empty_maps(env: Env) -> None:
    _alpha(env)
    env.script(json.dumps({"generated_description": {"fr": "Synthèse.", "en": "Summary."}}))
    code, output, _ = env.run()
    assert code == 0, output
    row = env.project(ALPHA)
    assert row.public_description == {}
    assert row.internal_description == {}
    assert row.generated_description == {"fr": "Synthèse.", "en": "Summary."}


# E04-REQ-12, AD-43: an over-long generated value is cut, and the record file says so
def test_over_long_generated_value_is_cut(env: Env) -> None:
    _alpha(env)
    env.monkeypatch.setenv("COA_EXTRACT_GENERATED_MAX_CHARS", "100")
    long_en = ("This sentence has a few words. " * 8).strip()
    env.script(answer(generated={"fr": "Court.", "en": long_en}))
    code, output, _ = env.run()
    assert code == 0, output
    en = env.project(ALPHA).generated_description["en"]
    assert len(en) <= 100
    assert en.endswith("words.")
    assert env.record(ALPHA)["truncated_generated"] == ["en"]


def _assert_untouched(env: Env, before: Any) -> None:
    row = env.project(ALPHA)
    for column in (*EXTRACTION_COLUMNS, "updated_at", "description"):
        assert getattr(row, column) == getattr(before, column), column


# E04-REQ-20, AD-42, AD-43: no JSON object on every call
def test_no_json_after_retries_is_rejected(env: Env) -> None:
    _alpha(env)
    before = env.project(ALPHA)
    model = env.script(SECRET, SECRET, f"still {SECRET}")
    code, output, run_id = env.run()
    assert code == 0, output
    assert len(model.calls) == 3
    _assert_untouched(env, before)
    (attempt,) = env.attempts()
    assert attempt.status == "rejected"
    assert attempt.reason == "no JSON object in the answer after 3 calls"
    assert attempt.run_id == run_id
    assert SECRET not in output
    record = env.record(ALPHA)
    assert record["status"] == "rejected"
    assert record["reason"] == attempt.reason
    assert record["llm_output"] == f"still {SECRET}"
    assert record["result"] is None
    assert record["last_attempt"] is None


# E04-REQ-20, E04-REQ-25, AD-47: a later invalid answer keeps the written values and trace
def test_invalid_answer_keeps_written_values_and_sets_last_attempt(env: Env) -> None:
    _alpha(env)
    env.script(FULL_ANSWER)
    code, output, first_run = env.run()
    assert code == 0, output
    written = env.project(ALPHA)

    env.document("2026/new.pdf", docs.pdf("New dossier text"))
    env.seed(
        lambda c: add_file(
            c, SYSTEM, "oscar:contractdocument:9", "oscar:activity:1", "2026/new.pdf"
        )
    )
    env.script(answer(generated={"fr": SECRET}))
    code, output, second_run = env.run()
    assert code == 0, output
    _assert_untouched(env, written)

    first, second = env.attempts()
    assert first.status == "written"
    assert second.status == "rejected"
    assert second.reason == "generated_description: missing configured languages en"
    assert second.work_key != first.work_key
    assert SECRET not in second.reason
    assert SECRET not in output

    record = env.record(ALPHA)
    assert record["status"] == "written"
    assert record["run_id"] == str(first_run)
    last = record["last_attempt"]
    assert last["status"] == "rejected"
    assert last["run_id"] == str(second_run)
    assert last["reason"] == second.reason
    assert "last_attempt" not in last
    assert len(last["documents"]) == 4


# E04-REQ-29: no text, no call
def test_project_without_text_is_no_text(env: Env) -> None:
    env.document("img/scan.pdf", docs.png())
    env.seed(
        lambda c: add_project(c, SYSTEM, ALPHA, "Alpha"),
        lambda c: add_funding(c, SYSTEM, "oscar:activity:1", ALPHA),
        lambda c: add_file(
            c,
            SYSTEM,
            "oscar:contractdocument:1",
            "oscar:activity:1",
            "img/scan.pdf",
            mime_type="application/pdf",
        ),
    )
    before = env.project(ALPHA)
    model = env.script()
    code, output, _ = env.run()
    assert code == 0, output
    assert model.calls == []
    _assert_untouched(env, before)
    (attempt,) = env.attempts()
    assert attempt.status == "no_text"
    record = env.record(ALPHA)
    assert record["status"] == "no_text"
    assert record["llm_output"] is None
    assert [d["status"] for d in record["documents"]] == ["unsupported"]

    # Unchanged files: not processed again.
    code, output, _ = env.run()
    assert code == 0, output
    assert len(env.attempts()) == 1


# E04-REQ-19, AD-45: a new file version creates work for its project only
def test_new_file_version_creates_work_for_that_project_only(env: Env) -> None:
    for n, name in ((1, "Alpha"), (2, "Beta")):
        env.document(f"p{n}/a.pdf", docs.pdf(f"{name} text"))
        env.seed(
            lambda c, n=n, name=name: add_project(c, SYSTEM, f"oscar:project:{n}", name),
            lambda c, n=n: add_funding(c, SYSTEM, f"oscar:activity:{n}", f"oscar:project:{n}"),
            lambda c, n=n: add_file(
                c, SYSTEM, f"oscar:contractdocument:{n}", f"oscar:activity:{n}", f"p{n}/a.pdf"
            ),
        )
    model = env.script(answer(), answer())
    code, output, _ = env.run()
    assert code == 0, output
    assert ["- Project: Alpha" in p for p in model.prompts()] == [True, False]

    model = env.script()
    code, output, _ = env.run()
    assert code == 0, output
    assert model.calls == []

    env.document("p2/b.pdf", docs.pdf("Beta new text"))
    env.seed(
        lambda c: add_file(c, SYSTEM, "oscar:contractdocument:7", "oscar:activity:2", "p2/b.pdf")
    )
    model = env.script(answer())
    code, output, _ = env.run()
    assert code == 0, output
    (prompt,) = model.prompts()
    assert "- Project: Beta" in prompt
    assert "Beta new text" in prompt
    assert len(env.attempts("oscar:project:1")) == 1
    assert len(env.attempts("oscar:project:2")) == 2


# AD-45: projects never extracted come first, then by source_key
def test_never_extracted_projects_come_first(env: Env) -> None:
    for n in (1, 2, 3):
        env.document(f"p{n}/a.pdf", docs.pdf(f"Project {n} text"))
        env.seed(
            lambda c, n=n: add_project(c, SYSTEM, f"oscar:project:{n}", f"P{n}"),
            lambda c, n=n: add_funding(c, SYSTEM, f"oscar:activity:{n}", f"oscar:project:{n}"),
            lambda c, n=n: add_file(
                c, SYSTEM, f"oscar:contractdocument:{n}", f"oscar:activity:{n}", f"p{n}/a.pdf"
            ),
        )
    env.seed(
        lambda c: c.execute(
            project.update()
            .where(project.c.source_key == "oscar:project:1")
            .values(extracted_at=datetime(2026, 1, 1, tzinfo=UTC))
        )
    )
    model = env.script(answer(), answer(), answer())
    code, output, _ = env.run()
    assert code == 0, output
    names = [next(line for line in p.splitlines() if "- Project:" in line) for p in model.prompts()]
    assert names == ["- Project: P2", "- Project: P3", "- Project: P1"]


# AD-47: the record file cannot be written
@pytest.mark.parametrize("kind", ["read-only", "not a directory"])
def test_unwritable_record_file_fails_the_run(env: Env, tmp_path: Path, kind: str) -> None:
    _alpha(env)
    if kind == "read-only":
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            pytest.skip("root ignores directory permissions")
        env.output.mkdir()
        env.output.chmod(0o500)
    else:
        blocker = tmp_path / "blocker"
        blocker.write_text("a file", encoding="utf-8")
        env.monkeypatch.setenv("COA_EXTRACT_OUTPUT_DIR", str(blocker / "records"))
    before = env.project(ALPHA)
    env.script(FULL_ANSWER)
    try:
        code, output, run_id = env.run()
    finally:
        if env.output.exists():
            env.output.chmod(0o700)
    assert code == 1, output
    assert "extract generate failed" in output
    run = env.run_row(run_id)
    assert run.status == "failed"
    assert run.error.split(":")[0] in {"PermissionError", "NotADirectoryError", "FileExistsError"}
    _assert_untouched(env, before)
    assert env.attempts() == []


# AD-48: the project is soft-deleted between selection and write
def test_project_deleted_during_the_run_gets_no_attempt(env: Env) -> None:
    _alpha(env)
    before = env.project(ALPHA)

    def delete_project() -> None:
        engine = env.engine()
        soft_delete_project(engine, SYSTEM, ALPHA)
        engine.dispose()

    env.script(FULL_ANSWER, on_call=delete_project)
    code, output, run_id = env.run()
    assert code == 0, output
    assert "project skipped" in output
    assert env.attempts() == []
    row = env.project(ALPHA)
    assert row.deleted_at is not None
    for column in EXTRACTION_COLUMNS:
        assert getattr(row, column) == getattr(before, column), column
    assert env.run_row(run_id).status == "succeeded"


# AD-48: the project is soft-deleted during a call whose answer is rejected
def test_project_deleted_during_rejected_call_gets_no_attempt(env: Env) -> None:
    _alpha(env)

    def delete_project() -> None:
        engine = env.engine()
        soft_delete_project(engine, SYSTEM, ALPHA)
        engine.dispose()

    model = env.script(SECRET, SECRET, SECRET, on_call=delete_project)
    code, output, run_id = env.run()
    assert code == 0, output
    assert len(model.calls) == 3
    assert "project skipped" in output
    assert env.attempts() == []
    assert env.run_row(run_id).status == "succeeded"


# Configuration error: a document root that does not exist
def test_missing_document_root_exits_2(env: Env, tmp_path: Path) -> None:
    env.monkeypatch.setenv("COA_OSCAR_DOCUMENT_ROOT", str(tmp_path / "not-mounted"))
    model = env.script()
    code, output, _ = env.run()
    assert code == 2, output
    assert "COA_OSCAR_DOCUMENT_ROOT" in output
    assert model.calls == []
    assert env.runs() == []


# AD-39, story Decision 2026-12-16: an invalid template exits 2 before any connection or call
@pytest.mark.parametrize(
    ("template", "named"),
    [
        ("$documents $response_format $unknown", "$unknown"),
        ("No documents here. $response_format", "$documents"),
    ],
)
def test_invalid_template_exits_2(env: Env, tmp_path: Path, template: str, named: str) -> None:
    path = tmp_path / "prompt.md"
    path.write_text(template, encoding="utf-8")
    env.monkeypatch.setenv("COA_EXTRACT_PROMPT_TEMPLATE", str(path))
    env.monkeypatch.setenv("COA_TARGET_DATABASE_URL", UNREACHABLE)
    model = env.script()
    code, output, _ = env.run()
    assert code == 2, output
    assert named in output
    assert "configuration error" in output
    assert model.calls == []
    assert env.runs() == []


# Configuration errors exit 2 without a database connection
@pytest.mark.parametrize(
    ("setting", "value"),
    [
        ("COA_EXTRACT_DOCUMENT_TYPES", None),
        ("COA_EXTRACT_OUTPUT_DIR", None),
        ("COA_LLM_MODEL", None),
        ("COA_LLM_API_KEY", None),
        ("COA_OSCAR_DOCUMENT_ROOT", None),
        ("COA_EXTRACT_GENERATED_LANGUAGES", "fr,english"),
        ("COA_EXTRACT_MAX_INPUT_CHARS", "10"),
    ],
)
def test_configuration_error_exits_2_naming_the_setting(
    env: Env, setting: str, value: str | None
) -> None:
    if value is None:
        env.monkeypatch.delenv(setting)
    else:
        env.monkeypatch.setenv(setting, value)
    env.monkeypatch.setenv("COA_TARGET_DATABASE_URL", UNREACHABLE)
    code, output, _ = env.run()
    assert code == 2, output
    assert setting in output
    assert "connection" not in output.lower()
    assert env.runs() == []


def test_unreachable_target_exits_1(env: Env) -> None:
    env.monkeypatch.setenv("COA_TARGET_DATABASE_URL", UNREACHABLE)
    code, output, _ = env.run()
    assert code == 1, output
    assert "target unreachable" in output


# AD-5, AD-25: another extract generate holds the lock
def test_lock_held_skips_and_exits_0(env: Env) -> None:
    _alpha(env)
    model = env.script()
    holder = env.engine()
    with holder.connect() as conn:
        conn.execute(text("select pg_advisory_lock(:k)"), {"k": cli.EXTRACT_LOCK_KEY})
        code, output, run_id = env.run()
        conn.execute(text("select pg_advisory_unlock(:k)"), {"k": cli.EXTRACT_LOCK_KEY})
    holder.dispose()

    assert code == 0, output
    assert "extract generate skipped" in output
    assert model.calls == []
    assert env.attempts() == []
    (run,) = env.runs()
    assert (run.id, run.command, run.status) == (run_id, "extract generate", "skipped")
    assert run.ended_at is not None
    assert run.counts == {}


# AD-5: the refresh lock does not block extraction; the keys differ
def test_refresh_lock_does_not_block_extraction(env: Env) -> None:
    _alpha(env)
    env.script(FULL_ANSWER)
    holder = env.engine()
    with holder.connect() as conn:
        conn.execute(text("select pg_advisory_lock(:k)"), {"k": cli.REFRESH_LOCK_KEY})
        code, output, run_id = env.run()
        conn.execute(text("select pg_advisory_unlock(:k)"), {"k": cli.REFRESH_LOCK_KEY})
    holder.dispose()
    assert code == 0, output
    assert env.run_row(run_id).status == "succeeded"
    assert len(env.attempts()) == 1


# AD-24: stale extract rows become abandoned; refresh rows are untouched
def test_stale_running_row_is_abandoned_and_refresh_rows_untouched(env: Env) -> None:
    stale, refresh_running, refresh_done = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    engine = env.engine()
    with engine.begin() as conn:
        conn.execute(
            text(
                "insert into coa_internal.run (id, command, started_at, status, ended_at) values "
                "(:stale, 'extract generate', now() - interval '1 hour', 'running', null), "
                "(:running, 'refresh', now() - interval '1 hour', 'running', null), "
                "(:done, 'refresh', now() - interval '2 hour', 'succeeded', now())"
            ),
            {"stale": stale, "running": refresh_running, "done": refresh_done},
        )
        refresh_before = list(
            conn.execute(text("select * from coa_internal.run where command = 'refresh'"))
        )
    engine.dispose()

    code, output, run_id = env.run()
    assert code == 0, output
    assert env.run_row(stale).status == "abandoned"
    assert env.run_row(run_id).status == "succeeded"
    refresh_after = [r for r in env.runs() if r.command == "refresh"]
    assert sorted(refresh_after, key=lambda r: r.id) == sorted(refresh_before, key=lambda r: r.id)


# INV-10: a refresh after an extraction leaves the extraction columns alone
def test_refresh_leaves_extraction_columns_untouched(env: Env) -> None:
    snapshot = two_tree_snapshot()
    (file,) = snapshot.file_versions
    file = file.model_copy(update={"source_document_type_id": "25"})
    snapshot = replace(snapshot, file_versions=(file,))
    env.document(file.source_path, docs.pdf("Alpha snapshot text"))

    engine = env.engine()

    def refresh(s: Any) -> None:
        with engine.connect() as conn:
            plan = plan_refresh(s, conn, SYSTEM, 1.0)
        apply_plan(plan, engine, lambda counts: None)

    refresh(snapshot)
    env.script(FULL_ANSWER)
    code, output, _ = env.run()
    assert code == 0, output
    extracted = env.project(ALPHA)
    assert extracted.generated_description == {
        "fr": "Synthèse générée.",
        "en": "Generated summary.",
    }

    refresh(snapshot)
    assert env.project(ALPHA) == extracted

    renamed = replace(
        snapshot,
        projects=tuple(
            p.model_copy(update={"name": "Alpha renamed"}) if p.source_key == ALPHA else p
            for p in snapshot.projects
        ),
    )
    refresh(renamed)
    after = env.project(ALPHA)
    assert after.name == "Alpha renamed"
    assert after.updated_at > extracted.updated_at
    for column in EXTRACTION_COLUMNS:
        assert getattr(after, column) == getattr(extracted, column), column
    engine.dispose()


# Story 2: zips, ILaaS failures, run cap, --retry-rejected and run counts

COUNT_KEYS = {
    "files_processed",
    "projects_written",
    "projects_rejected",
    "projects_no_text",
    "projects_pending",
}


def _project(env: Env, n: int, files: dict[str, bytes]) -> str:
    """Project `oscar:project:<n>` named `P<n>`, one funding, one type 25 file per entry."""
    key = f"oscar:project:{n}"
    for path, data in files.items():
        env.document(path, data)
    steps: list[Any] = [
        lambda c: add_project(c, SYSTEM, key, f"P{n}"),
        lambda c: add_funding(c, SYSTEM, f"oscar:activity:{n}", key),
    ]
    for index, path in enumerate(files):
        steps.append(
            lambda c, index=index, path=path: add_file(
                c, SYSTEM, f"oscar:contractdocument:{n}{index}", f"oscar:activity:{n}", path
            )
        )
    env.seed(*steps)
    return key


def _projects(env: Env, count: int) -> list[str]:
    return [_project(env, n, {f"p{n}/a.pdf": docs.pdf(f"P{n} text")}) for n in range(1, count + 1)]


def _tree(root: Path) -> dict[str, bytes]:
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}


def _names(model: ScriptedChatModel) -> list[str]:
    return [next(line for line in p.splitlines() if "- Project:" in line) for p in model.prompts()]


# Verify E04-REQ-05, -06, AD-44: a type 25 zip holding a PDF and a DOCX
def test_zip_entries_are_read_and_unpacked_outside_the_document_root(
    env: Env, tmp_path: Path
) -> None:
    system_tmp = tmp_path / "system-tmp"
    system_tmp.mkdir()
    env.monkeypatch.setattr(tempfile, "tempdir", str(system_tmp))
    archive = docs.zip_of(
        {
            "dossier/resume.pdf": docs.pdf("Zipped PDF text"),
            "dossier/annexe.docx": docs.docx("Zipped DOCX text"),
        }
    )
    _project(env, 1, {"2026/dossier.zip": archive})
    before = _tree(env.root)
    model = env.script(answer())

    code, output, run_id = env.run()
    assert code == 0, output
    (prompt,) = model.prompts()
    assert (
        "=== Document 1: dossier.zip / dossier/annexe.docx (Dossier déposé) ===\n"
        "Zipped DOCX text" in prompt
    )
    assert "=== Document 2: dossier.zip / dossier/resume.pdf (Dossier déposé) ===" in prompt
    assert "Zipped PDF text" in prompt
    record = env.record("oscar:project:1")
    assert [(d["file_name"], d["entry"], d["status"]) for d in record["documents"]] == [
        ("dossier.zip", "dossier/annexe.docx", "read"),
        ("dossier.zip", "dossier/resume.pdf", "read"),
    ]
    assert list(system_tmp.iterdir()) == []
    assert _tree(env.root) == before
    assert env.run_row(run_id).counts["files_processed"] == 1


# Verify E04-REQ-21, AD-41: ILaaS unavailable on the second project
def test_connection_error_stops_the_run(env: Env) -> None:
    first, second, third = _projects(env, 3)
    model = env.script(answer(), ModelConnectionError(f"down {SECRET}"))

    code, output, run_id = env.run()
    assert code == 1, output
    assert len(model.calls) == 2
    assert "ilaas unavailable" in output
    assert SECRET not in output
    assert env.project(first).generated_description != {}
    assert [a.project_key for a in env.attempts()] == [first]
    assert env.project(second).extracted_at is None
    assert not (env.output / SYSTEM / f"{second.replace(':', '_')}.json").exists()
    run = env.run_row(run_id)
    assert run.status == "failed"
    assert run.error == "ModelUnavailable: ILaaS unavailable: ModelConnectionError"
    assert run.counts == {
        "files_processed": 2,
        "projects_written": 1,
        "projects_rejected": 0,
        "projects_no_text": 0,
        "projects_pending": 2,
    }
    assert (run.created, run.updated, run.deleted, run.restored) == (None, None, None, None)

    # The next run starts again with the interrupted project.
    model = env.script(answer(), answer())
    code, output, _ = env.run()
    assert code == 0, output
    assert _names(model) == ["- Project: P2", "- Project: P3"]
    assert third in {a.project_key for a in env.attempts()}


# Verify E04-REQ-28, E04-REQ-27, AD-40: bad calls reject and the run goes on; retry
def test_bad_calls_reject_then_retry_rejected_processes_them_again(env: Env) -> None:
    a, b, c = _projects(env, 3)
    env.script(
        ModelTimeoutError(f"slow {SECRET}"), ModelInvalidRequestError(f"bad {SECRET}"), answer()
    )
    code, output, run_id = env.run()
    assert code == 0, output
    assert SECRET not in output
    by_key = {row.project_key: row for row in env.attempts()}
    assert by_key[a].status == "rejected"
    assert by_key[a].reason == "model call timed out"
    assert by_key[b].status == "rejected"
    assert by_key[b].reason == "model call refused: invalid request (HTTP 400)"
    assert by_key[c].status == "written"
    assert not any(row.retried for row in by_key.values())
    assert env.record(a)["reason"] == "model call timed out"
    assert env.record(a)["llm_output"] is None
    assert env.project(a).extracted_at is None
    run = env.run_row(run_id)
    assert run.status == "succeeded"
    assert run.counts == {
        "files_processed": 3,
        "projects_written": 1,
        "projects_rejected": 2,
        "projects_no_text": 0,
        "projects_pending": 0,
    }

    # Without --retry-rejected: no call for A or B.
    model = env.script()
    code, output, _ = env.run()
    assert code == 0, output
    assert model.calls == []
    assert len(env.attempts()) == 3

    # With --retry-rejected: A and B again, marked retried; C is not called.
    model = env.script(answer(), answer())
    code, output, run_id = env.run("--retry-rejected")
    assert code == 0, output
    assert _names(model) == ["- Project: P1", "- Project: P2"]
    retried = env.attempts()[3:]
    assert [(r.project_key, r.status, r.retried) for r in retried] == [
        (a, "written", True),
        (b, "written", True),
    ]
    assert env.run_row(run_id).counts["projects_written"] == 2

    # Written now: --retry-rejected finds nothing.
    model = env.script()
    code, output, _ = env.run("--retry-rejected")
    assert code == 0, output
    assert model.calls == []


# AD-40: a project rejected under an older work key is new work, not a retry
def test_new_work_key_after_rejection_is_not_retried(env: Env) -> None:
    (a,) = _projects(env, 1)
    env.script(ModelTimeoutError("slow"))
    assert env.run()[0] == 0
    env.document("p1/b.pdf", docs.pdf("New text"))
    env.seed(
        lambda c: add_file(c, SYSTEM, "oscar:contractdocument:19", "oscar:activity:1", "p1/b.pdf")
    )
    env.script(answer())
    code, output, _ = env.run("--retry-rejected")
    assert code == 0, output
    assert [(r.status, r.retried) for r in env.attempts(a)] == [
        ("rejected", False),
        ("written", False),
    ]


# Verify E04-REQ-22, AD-45: five pending projects, cap 2
def test_run_cap_leaves_the_rest_for_the_next_run(env: Env) -> None:
    env.monkeypatch.setenv("COA_EXTRACT_MAX_PROJECTS_PER_RUN", "2")
    _projects(env, 5)
    expected = [["P1", "P2"], ["P3", "P4"], ["P5"]]
    for names, pending in zip(expected, (3, 1, 0), strict=True):
        model = env.script(*[answer()] * len(names))
        code, output, run_id = env.run()
        assert code == 0, output
        assert _names(model) == [f"- Project: {n}" for n in names]
        counts = env.run_row(run_id).counts
        assert counts["projects_written"] == len(names)
        assert counts["projects_pending"] == pending
    assert len(env.attempts()) == 5


# AD-45: the cap counts rejected projects too
def test_run_cap_counts_rejected_projects(env: Env) -> None:
    env.monkeypatch.setenv("COA_EXTRACT_MAX_PROJECTS_PER_RUN", "1")
    _projects(env, 2)
    model = env.script(ModelTimeoutError("slow"))
    code, output, run_id = env.run()
    assert code == 0, output
    assert len(model.calls) == 1
    assert env.run_row(run_id).counts["projects_pending"] == 1


# Verify E04-REQ-23 (SC-4), AD-24: written, rejected, no_text and a zip in one run
def test_run_counts_hold_every_outcome(env: Env) -> None:
    _project(env, 1, {"p1/a.pdf": docs.pdf("P1 text"), "p1/b.docx": docs.docx("P1 annex")})
    _project(env, 2, {"p2/a.pdf": docs.pdf("P2 text")})
    _project(env, 3, {"p3/scan.pdf": docs.png()})
    _project(env, 4, {"p4/dossier.zip": docs.plain_zip("P4 zipped text")})
    env.script(answer(), ModelTimeoutError("slow"), answer())
    code, output, run_id = env.run()
    assert code == 0, output
    run = env.run_row(run_id)
    assert set(run.counts) == COUNT_KEYS
    assert run.counts == {
        "files_processed": 5,
        "projects_written": 2,
        "projects_rejected": 1,
        "projects_no_text": 1,
        "projects_pending": 0,
    }
    assert (run.created, run.updated, run.deleted, run.restored) == (None, None, None, None)
    assert "P4 zipped text" in env.model.prompts()[-1]  # type: ignore[union-attr]


# AD-24: a run that fails before selection writes zero counts
def test_failure_before_selection_writes_zero_counts(env: Env) -> None:
    _projects(env, 1)

    def broken(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("selection broke")

    env.monkeypatch.setattr("coa.extraction.run.pending_projects", broken)
    code, output, run_id = env.run()
    assert code == 1, output
    run = env.run_row(run_id)
    assert run.status == "failed"
    assert run.counts == dict.fromkeys(COUNT_KEYS, 0)


# A model error that is neither a bad call nor unavailable fails the run without its body
def test_unclassified_model_error_fails_the_run(env: Env) -> None:
    _projects(env, 2)
    env.script(ModelNotFoundError(f"no such model {SECRET}"))
    code, output, run_id = env.run()
    assert code == 1, output
    assert "extract generate failed" in output
    assert SECRET not in output
    run = env.run_row(run_id)
    assert run.error == "ModelCallFailed: model call failed: ModelNotFoundError"
    assert run.counts["projects_pending"] == 2
    assert env.attempts() == []


# AD-24: a file version that cannot be opened is not counted in files_processed
def test_missing_file_is_not_counted(env: Env) -> None:
    _project(env, 1, {"p1/a.pdf": docs.pdf("P1 text"), "p1/gone.pdf": docs.pdf("gone")})
    (env.root / "p1/gone.pdf").unlink()
    env.script(answer())
    code, output, run_id = env.run()
    assert code == 0, output
    assert env.run_row(run_id).counts["files_processed"] == 1
    statuses = sorted(d["status"] for d in env.record("oscar:project:1")["documents"])
    assert statuses == ["read", "unreadable"]

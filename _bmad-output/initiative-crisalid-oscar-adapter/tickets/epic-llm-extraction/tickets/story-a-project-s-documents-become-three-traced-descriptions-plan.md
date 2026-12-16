---
title: "A project's documents become three traced descriptions"
type: feature
ticket: '1'
created: '2026-12-16'
status: built
baseline_revision: 'cf3d5a38f57e8736fd36048d9d05257106b3b800'
route: full
route_source: auto
risk: high
review: quick
review_source: pinned
lenses_ran: [quick]
review_loop_iteration: 0
context:
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-llm-extraction/tickets/story-a-project-s-documents-become-three-traced-descriptions.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-llm-extraction/arch-epic-llm-extraction/arch-epic-llm-extraction.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-llm-extraction/epic-llm-extraction.md
  - _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Traces:** E04-REQ-01, E04-REQ-02, E04-REQ-03, E04-REQ-04, E04-REQ-08, E04-REQ-09, E04-REQ-10, E04-REQ-11, E04-REQ-12, E04-REQ-13, E04-REQ-24, E04-REQ-25, E04-REQ-26, E04-REQ-14, E04-REQ-15, E04-REQ-16, E04-REQ-17, E04-REQ-18, E04-REQ-19, E04-REQ-20, E04-REQ-29; SC-4; INV-1, INV-2, INV-5, INV-9, INV-10

**Problem:** COA exposes only Oscar's own `description`, often empty or very short; projects' attached documents hold richer descriptions that never reach CDB.

**Approach:** Add `coa extract generate` (new package `coa.extraction`, migration `0005`): per pending project, read its live configured-type file versions through `open_document()`, turn them into text with Kreuzberg, send one prompt to the model, validate the JSON answer, write a record file, then write the three language maps and metadata to `coa.project` with an attempt row in one transaction. The story file's Requirements list is the binding acceptance list; every clause in it holds, read with the tech design's contracts.

## Boundaries & Constraints

**Always:** INV-1 (Oscar read only), INV-2 (Oscar unchanged: files opened only via `open_document()`, nothing written under the document root), INV-5 (no rule of what is public in code; it lives in the template), INV-9 (contract change by migration `0005`, version `0.2.0`), INV-10 (`coa refresh` never calls the LLM and leaves extraction columns untouched). Configuration errors, invalid template included, exit 2 before any database connection or model call (story Decision 2026-12-16, overrides tech design exit 1). Any other failure: run `failed`, exit 1. Rejection reasons, logs and record files carry no document text and no answer value (only the record file's `llm_output`/`result` hold what the model returned).

**Never:** Zip unpacking, `COA_EXTRACT_MAX_FILE_BYTES`, `COA_EXTRACT_MAX_UNZIPPED_BYTES`, the run cap, ILaaS error classes, `--retry-rejected` and `run.counts` (story 4.2; until then any model call error fails the run). No extraction field on `ProjectRecord` (AD-16). No change to refresh behaviour, exit codes, run rows or fingerprints. No provider structured output. No real ILaaS call or real Oscar file in tests. No OCR.

## I/O & Edge-Case Matrix

| ID | Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----|----------|--------------|---------------------------|----------------|
| E04-REQ-01, E04-REQ-02 | Type and liveness filter | Type 25 PDF, type 3 PDF, deleted type 25 DOCX; a deleted project with files | Prompt holds only the live type 25 PDF; deleted project not processed | — |
| E04-REQ-03, E04-REQ-04 | Three formats, wrong MIME | PDF, DOCX, XLSX of type 25 with wrong `mime_type` | One model call; three headed texts; record file lists three `read` documents | — |
| E04-REQ-29 | No text | Only file is a PNG | `no_text`, no model call, columns unchanged, attempt row `no_text` | — |
| E04-REQ-08..13, -16, -17 | Valid answer | public `{fr,en}`, internal `{fr}`, generated `{fr,en}` | Columns equal the answer; source keys, model, prompt version, `extracted_at`, `updated_at` set; one `written` attempt | — |
| E04-REQ-26 | Nothing copied | Answer with empty public and internal | Both `{}`; generated filled | — |
| E04-REQ-12 | Over-long generated | `en` over `GENERATED_MAX_CHARS` | Cut after last sentence end within limit; `truncated_generated: ["en"]` | — |
| E04-REQ-20, E04-REQ-25 | Invalid answer | No JSON on all 3 calls; or generated missing `en` | `rejected`, reason without answer text, columns unchanged, record file `last_attempt` set when a written trace exists | — |
| E04-REQ-19 | Process once | Second run unchanged; then a new type 25 file version | No model call; then one call for that project only | — |
| E04-REQ-18 | Oscar value kept | Any written project | `description` unchanged | — |
| INV-10 | Refresh after extraction | Same snapshot applied again | Extraction columns and `updated_at` unchanged | — |
| E04-REQ-15 | Record file unwritable | Output directory read-only | Run `failed`, exit 1; columns and attempt rows unchanged | Fail run |
| E04-REQ-02 | Deleted mid-run | Project soft-deleted between selection and write | No attempt row; skip logged | Log, continue |
| INV-9 | Template invalid | `$unknown`, or no `$documents` | Exit 2, error names the problem, no model call | Exit 2 |

</frozen-after-approval>

## Code Map

- `src/coa/cli.py` -- `refresh` command: reuse `_configure_logging`, `_read_settings`, `_message`, `_error_text`, `_database_error`. Generalise `_RunRow` (hardcodes `REFRESH_COMMAND`, `institution: str`) with a `command` field and `institution: str | None`; parameterise `_try_lock`/`_unlock` by key. Refresh behaviour must not change.
- `src/coa/oscar/documents.py` -- `open_document(source_path, settings=None)`: with `None` it reads `COA_OSCAR_DOCUMENT_ROOT` itself; call it that way (OscarSettings needs a DB URL).
- `src/coa/target/tables.py` -- add seven columns to `project` and table `extraction_attempt` (schema `coa_internal`); `run` table pattern to copy.
- `src/coa/target/version.py` -- `TARGET_MODEL_VERSION` → `0.2.0`.
- `src/coa/target/migrations/versions/0004_run_table.py` -- frozen-inline pattern for `0005`; `0003` writes `coa_meta.model_version`.
- `src/coa/sync/canonical.py` -- `fingerprint_of_form(dict)` = SHA-256 of canonical JSON (AD-22): use for `config_version` and `work_key`.
- `src/coa/sync/refresh.py` -- `_write`/`_update_params` touch only record columns, so refresh already leaves extraction columns alone; do not edit.
- `tests/conftest.py` -- `target_db` fixture, `TargetDatabase.upgrade/downgrade`.
- `tests/integration/test_cli_refresh.py:159` -- validates DB rows into `ProjectRecord` (`extra="forbid"`): must drop the seven extraction columns there. Lock/abandon tests at 323–380 are the pattern for extract.
- `tests/integration/test_migrations.py:51`, `tests/integration/test_target_tables.py:121` -- assert head `0004`: change to `0005`. `test_autogenerate_finds_no_drift` guards tables vs migration.
- `tests/snapshots.py`, `tests/integration/test_apply_plan.py` -- `two_tree_snapshot` and `plan_refresh`/`apply_plan` usage for the INV-10 test.
- `/home/joachim/PycharmProjects/crisalid-agents/trm/llm.py`, `tests/fake_llm.py` -- `parse_json_object`, `StructuredLLM`, `ScriptedChatModel` to copy (sync, typed). Do not copy the answer excerpt into `LLMJsonError`'s message.
- Kreuzberg 4.10.4 (checked): `kreuzberg.extract_bytes_sync(data, mime_type, ExtractionConfig(disable_ocr=True, use_cache=False)).content`; failures raise `kreuzberg.KreuzbergError`. Hand-built minimal PDF/DOCX/XLSX bytes parse (probe in scratchpad), so tests build fixtures in code.

## Tasks & Acceptance

**Execution:**
- [x] `pyproject.toml`, `uv.lock` -- `uv add langchain-openai~=1.8.10 langchain-core kreuzberg~=4.10.4` (pin `langchain-core` to the resolved minor, `~=`) -- direct imports of `langchain_core` need their own pin.
- [x] `src/coa/target/tables.py`, `src/coa/target/version.py`, `src/coa/target/migrations/versions/0005_project_extraction.py` -- columns, CHECKs, attempt table with status CHECK and index, `0.2.0`, downgrade (frozen inline) -- AD-38, AD-41, INV-9.
- [x] `src/coa/extraction/settings.py` -- `ExtractionSettings` (`COA_EXTRACT_*`, `COA_SOURCE_SYSTEM`, `COA_OSCAR_DOCUMENT_ROOT`, `COA_TARGET_DATABASE_URL`), `LLMSettings` (`COA_LLM_*`); comma lists via `NoDecode` + validator -- AD-39.
- [x] `src/coa/extraction/config.py`, `default_prompt.md` -- load template, check identifiers, `prompt_version`, `config_version`, render -- AD-39, AD-40, E04-REQ-14.
- [x] `src/coa/extraction/documents.py` -- `detect_type`, `TextExtractor` (Kreuzberg), per-document status, `build_documents()` with budget -- AD-44.
- [x] `src/coa/extraction/llm.py` -- `build_chat_model`, `parse_json_object`, `StructuredLLM` (sync) -- AD-42.
- [x] `src/coa/extraction/response.py` -- `ExtractionResponse`, normalise, language check, cut, reason without input -- AD-43.
- [x] `src/coa/extraction/records.py` -- record file build, keep-trace rule, atomic write -- AD-47.
- [x] `src/coa/extraction/work.py` -- pending projects query, work keys, order, per-project transaction -- AD-40, AD-41, AD-45 order, AD-48.
- [x] `src/coa/extraction/run.py` -- `generate(engine, settings, config, chat_model, run_id, log)` per-project loop -- E04 main path.
- [x] `src/coa/cli.py` -- `extract` sub-app, `generate` command: settings → exit 2, lock `EXTRACT_LOCK_KEY = 7165052435608138855` (`b"coa:extg"`), run row command `extract generate`, exits -- AD-5, AD-24.
- [x] `tests/fake_llm.py`, `tests/documents.py`, `tests/extraction_db.py` -- scripted `BaseChatModel`, PDF/DOCX/XLSX/zip/PNG byte builders, SQL seeding of project/funding/file_version rows.
- [x] `tests/unit/test_extraction_*.py` -- type detection, budget, normalisation, cut, reasons, template check, config version, record file rules.
- [x] `tests/integration/test_extract_generate.py`, `test_migrations.py`, `test_target_tables.py`, `test_cli_refresh.py` -- every story Verification row; head `0005`; migration round trip to `0004`; INV-10 via `apply_plan`.
- [x] `.env.example`, `README.md` -- new settings and command.

**Acceptance Criteria:**
- Every clause of the story's Requirements section holds and every row of its Verification table has a passing test.
- WHEN `uv run pytest` runs, `coa extract generate` on a stub project with PDF, DOCX and XLSX fixtures and a scripted model shall show the three language maps, a record file, a `written` attempt row, then a second run with no model call.
- `uv run ruff check .`, `uv run ruff format --check .` and `uv run mypy` shall pass.

## Implementation Notes

- Implemented by subagent as planned; extraction imports are local to the `extract generate` command, so `coa refresh` loads no LLM or Kreuzberg code (tested).
- Deviation from Code Map: `coa.extraction` must not import `coa.sync` (spine module table: `coa.target`, `coa.oscar` only). `config_version`/`work_key` use `coa/extraction/hashing.py` `sha256_of_json`, same AD-22 JSON form.
- Kreuzberg 4.10.4 stub omits `disable_ocr` (runtime accepts it): `# type: ignore[call-arg]` in `documents.py`.
- `0005` downgrade restores `model_version` `0.1.0`; `test_run_table.py` downgrade expectation adjusted accordingly.
- glibc 2.28 check (`debian:10`, Python 3.14 via uv, built wheel): Kreuzberg extracted a synthetic PDF.

## Plan Change Log

## Review Triage Log

**Pass 1 (quick):** high 1, medium 1, low 4, false 0, maybe-false 0. Patches 3, rejected 3, deferred 0.

| Finding | Verdict | Route | Evidence / action |
|---|---|---|---|
| Missing document root → every project `no_text` permanently | high | patch | `open_document` `resolve(strict=True)` raises `FileNotFoundError`, caught as `OSError` in `read_document`; settings field was plain `Path`. Fix: `DirectoryPath`, exit 2. |
| Deleted mid-run leaves record file saying `written` | low | rejected | Real, but needs refresh to delete the project during its own extraction; record files are a trace only, not read by CDB; fix needs restore logic. |
| Headers overflow budget → mislabelled `no_text` | low | rejected | Needs a ~970-char file name with `MAX_INPUT_CHARS ≥ 1000`; fix adds a branch. |
| `OSError` reading existing record file drops written trace | low | patch | Real (`_existing` catches `OSError`); direct correction: let it propagate so the run fails. |
| Colliding language keys (`FR`/`fr`) merged silently | low | rejected | Needs a model answer with case-duplicate keys; fix adds a rejection branch. |
| `record_failure` deleted-row branch untested | medium | patch | Only the `written` path test exists (`test_project_deleted_during_the_run_gets_no_attempt`). Add a rejected-path test. |

## Design Notes

- **Budget (AD-44):** each block is `header + "\n" + text`, blocks joined by `"\n\n"`. Body budget = `MAX_INPUT_CHARS` − headers − separators; water-fill: equal share, unused share of short bodies redistributed, longer bodies cut at their final share. `MAX_INPUT_CHARS` has `ge=1000`; if headers alone overflow, drop trailing documents from the prompt (`chars_sent` 0). Only `read` documents enter `$documents`; numbering follows them.
- **Statuses in story 1:** `read`, `unsupported` (not PDF/DOCX/XLSX by content, plain zip included), `unreadable` (`KreuzbergError` or `DocumentPathError`/`OSError` on open), `empty` (text blank after strip).
- **Reasons without input:** no-JSON → `"no JSON object in the answer after N calls"`; Pydantic → `"<field>: <error type>"` per error, `<field>` = `loc[0]` when it is a schema field, else `"(extra field)"`; language mismatch → names missing configured languages and the count of extra ones.
- **Cut:** last match of `[.!?…](?=\s)` whose punctuation index < limit; cut after it and `rstrip`; else hard cut at limit. `GENERATED_MAX_CHARS` `ge=100`.
- **Deleted project:** in the project transaction, `UPDATE … WHERE deleted_at IS NULL RETURNING id` (written) or `SELECT … FOR UPDATE` (rejected, no_text); no row → roll back, log `project skipped`, no attempt row. Record file is already written; acceptable (AD-47 order).
- **Record file trace:** keep top-level and set `last_attempt` only when the existing file parses and its top-level `status` is `written`; an existing file that does not parse is replaced, with a warning log.
- **One timestamp:** `extracted_at` from `datetime.now(UTC)` for both file and column.
- **Tests inject the model** by monkeypatching `coa.extraction.llm.build_chat_model`.

## Verification

**Commands:**
- `uv run pytest tests/unit tests/integration/test_extract_generate.py tests/integration/test_migrations.py tests/integration/test_target_tables.py` -- expected: all pass.
- `uv run pytest` -- expected: whole suite passes (refresh tests unchanged in behaviour).
- `uv run ruff check . && uv run ruff format --check . && uv run mypy` -- expected: clean.
- `uv build --wheel && unzip -l dist/*.whl | grep default_prompt.md` -- expected: template packaged.

**Manual checks:**
- Story Note: in a glibc 2.28 container (`debian:10`), install the built wheel with `kreuzberg` via `uv` and extract one PDF; report the result.

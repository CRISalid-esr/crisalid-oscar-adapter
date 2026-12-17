---
title: 'Extraction survives bad input and ILaaS failures, and Paris 1 passes the release gate'
type: feature
ticket: '2'
created: '2026-12-17'
status: built
baseline_revision: 'f8aae2ee9f9dacb0bdd79b431e741585893a2db7'
route: full
route_source: auto
risk: high
review: quick
review_source: pinned
lenses_ran: [quick]
review_loop_iteration: 0
context:
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-llm-extraction/tickets/story-extraction-survives-bad-input-and-ilaas-failures-and-paris-1.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-llm-extraction/arch-epic-llm-extraction/arch-epic-llm-extraction.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-llm-extraction/epic-llm-extraction.md
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Traces:** E04-REQ-05, E04-REQ-06, E04-REQ-07, E04-REQ-27, E04-REQ-28, E04-REQ-21, E04-REQ-22, E04-REQ-23; SC-4; INV-1, INV-2, INV-10

**Problem:** Story 4.1's `coa extract generate` leaves zips `unsupported`, fails the whole run on any model error, has no run cap, no `--retry-rejected` and writes no `run.counts`, so it cannot run safely over Paris 1's data.

**Approach:** Extend `coa.extraction`: unpack top-level zips into a per-project temporary directory with byte and path guards; classify model call errors into "bad call" (reject project, continue) and "unavailable" (stop run, exit 1); cap projects per run; add `--retry-rejected`; count outcomes into `run.counts` on success and failure. The story file's Requirements list is the binding acceptance list; every clause holds. A person then runs the SC-4 release gate on Paris 1 data.

## Boundaries & Constraints

**Always:** INV-1 (Oscar read only), INV-2 (Oscar unchanged: files opened only through `open_document()`; zips unpacked only under `tempfile.TemporaryDirectory(prefix="coa-extract-")`, never under the document root), INV-10 (`coa refresh` loads no extraction code and succeeds with ILaaS unreachable). Unzipped bytes are counted as written, not as declared. Rejection reasons and logs carry no document text and no HTTP response body.

**Never:** Change story 4.1's selection (beyond the retry rule), validation, write or record file behaviour. OCR; other fields; word-for-word checks. Import the `openai` module in `src/` (classify through `langchain_core.exceptions`). Real ILaaS or real Oscar files in tests (INV-4). Commit anything from the release gate run.

## I/O & Edge-Case Matrix

| ID | Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----|----------|--------------|---------------------------|----------------|
| E04-REQ-05, -06, AD-44 | Zip with PDF + DOCX | Type 25 zip | Two `read` documents with `entry` paths, headers `name / entry`; temp dir gone; document root unchanged | — |
| E04-REQ-06 | Extractor raises inside zip | Unexpected exception | Temp dir gone; exception propagates | Fail run |
| E04-REQ-07 | Zip bomb; `../x.pdf`; `/abs.pdf` | Each a file version beside a PDF | That file version `rejected_archive`; PDF still `read` | Mark, continue |
| AD-44 | Nested zip; oversize doc/entry | Zip in zip; bytes > `MAX_FILE_BYTES` | Inner archive `unsupported`; `rejected_file` | Mark, continue |
| E04-REQ-21, AD-41 | Connection error on project 2 | Scripted model raises | Run `failed`, exit 1; project 1 written; no attempt row for 2; counts written | Stop run |
| E04-REQ-21 | HTTP 401, 403, 429, 5xx | Real `ChatOpenAI`, mock transport | Classified unavailable | Stop run |
| E04-REQ-28 | Timeout A, HTTP 400 B, valid C | Scripted model | A, B `rejected` with reason; C written; run `succeeded` | Reject, continue |
| E04-REQ-27, AD-40 | Rerun without, then with `--retry-rejected` | A, B rejected at current key | First: no call; second: A, B called, attempts `retried` true | — |
| E04-REQ-22, AD-45 | 5 pending, cap 2 | `COA_EXTRACT_MAX_PROJECTS_PER_RUN=2` | 2 processed, `projects_pending` 3; next run 2 more | — |
| E04-REQ-23 (SC-4), AD-24 | written + rejected + no_text + zip | One run | `counts` has five keys with matching values; `created`..`restored` null | — |
| INV-10 | ILaaS unreachable | `COA_LLM_API_BASE` unreachable | `coa refresh` exit 0 | — |
| SC-4 | Paris 1 release gate | Local Paris 1 copy, real ILaaS | After runs to `projects_pending` 0 and one `--retry-rejected`, no live project with readable type 25 file lacks `fr`/`en` | Manual, person |

</frozen-after-approval>

## Code Map

- `src/coa/extraction/documents.py` -- `read_document`/`read_documents` return one `Document` per file version; `detect_type` returns `None` for plain zips. `Document.trace()` hardcodes `"entry": None`; `header()` lacks entry. `DocumentStatus` lacks `rejected_archive`, `rejected_file`. `build_documents` budget logic: keep.
- `src/coa/extraction/run.py` -- `_extract` calls `llm.json(prompt)`, catches only `LLMJsonError`; `generate` loops all pending, returns processed count; `_process` returns False on deleted-mid-run skip.
- `src/coa/extraction/work.py` -- `_latest_work_keys` (DISTINCT ON) returns key only; extend with status. `PendingProject` needs `retried: bool`; `_insert_attempt` writes `retried`. Column `extraction_attempt.retried` exists (`tables.py:301`), no migration.
- `src/coa/extraction/llm.py` -- `build_chat_model` already sets `timeout`/`max_retries` (AD-42 done); add error classification here.
- `src/coa/extraction/settings.py` -- add `extract_max_projects_per_run` (50, ge=1), `extract_max_file_bytes` (100 MiB, ge=1), `extract_max_unzipped_bytes` (200 MiB, ge=1). Not part of `config_version` (AD-40).
- `src/coa/cli.py:190` -- `_RunRow.finish(status, applied, error)` writes `counts` only from refresh counts; add an optional plain `counts` dict for extract (totals stay null). `extract_generate` (361–441): add `--retry-rejected`, pass counts, log `ilaas unavailable`.
- langchain-openai 1.8.10 maps openai errors to `langchain_core.exceptions`: `ModelConnectionError`, `ModelAuthenticationError` (401), `ModelPermissionDeniedError` (403), `ModelRateLimitError` (429), `ModelAPIError` (5xx), `ModelTimeoutError`, `ModelInvalidRequestError` (400), `ContextOverflowError` (400/context). `ModelTimeoutError` is not a `ModelConnectionError` subclass.
- `tests/fake_llm.py` -- `ScriptedChatModel.responses: list[str]`; allow an `Exception` entry to be raised.
- `tests/integration/test_extract_generate.py` -- `Env.run()` invokes `["extract","generate"]` with no args; extend with args. `_alpha`, `answer()`, `env` fixture to reuse.
- `tests/documents.py` -- `_zip(entries: dict[str,str])` text-only; add a bytes-entry zip builder.
- `tests/unit/test_extraction_documents.py` -- callers of `read_document` (single `Document`); update to the new return shape.
- `tests/integration/test_cli_refresh.py:115` -- `_run()` and env fixture for the INV-10 test.
- `.env.example`, `README.md` -- extraction settings section and `extract generate` description.

## Tasks & Acceptance

**Execution:**
- [x] `src/coa/extraction/settings.py` -- three new settings -- AD-44, AD-45.
- [x] `src/coa/extraction/documents.py` -- `Document.entry`; statuses `rejected_archive`, `rejected_file`; `detect_kind` adds `"archive"`; capped read of each file version; `read_project_documents(file_versions, extractor, limits, opener)` opening one `TemporaryDirectory` per project and unpacking archives with guards; header and trace show entry -- E04-REQ-05..07, AD-44.
- [x] `src/coa/extraction/llm.py` -- `classify_call_error(error) -> Literal["unavailable","bad_call"] | None`; `ModelUnavailable` exception -- AD-46.
- [x] `src/coa/extraction/work.py` -- latest attempt status; `pending_projects(..., retry_rejected)`; `PendingProject.retried`; `retried` in attempt insert -- AD-40.
- [x] `src/coa/extraction/run.py` -- bad call → `rejected` with reason; unavailable → raise `ModelUnavailable`; cap; `RunCounts` filled in place; `generate(..., counts, retry_rejected=False)` -- E04-REQ-21..23, -28, AD-41, AD-45.
- [x] `src/coa/cli.py` -- `--retry-rejected` option; `RunCounts` created before `generate`, written by `finish` on success and failure; exit codes unchanged -- AD-24.
- [x] `tests/fake_llm.py`, `tests/documents.py` -- scripted exceptions; zip builder with byte entries, nested zip, bomb, unsafe names.
- [x] `tests/unit/test_extraction_documents.py`, `tests/unit/test_extraction_llm.py` -- zip rows of the matrix; classification via real `ChatOpenAI` on `httpx.MockTransport` (401, 403, 429, 503, 400, timeout, connect error), `max_retries=0`.
- [x] `tests/integration/test_extract_generate.py`, `tests/integration/test_cli_refresh.py` -- CLI rows of the matrix; INV-10 refresh test.
- [x] `pyproject.toml`, `uv.lock` -- `httpx` in the dev group if tests import it.
- [x] `.env.example`, `README.md` -- new settings, `--retry-rejected`, failure classes, run counts, release gate steps.

**Acceptance Criteria:**
- Every clause of the story's Requirements section holds and every automated row of its Verification table has a passing test.
- `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run mypy` pass.

## Implementation Notes

- Archive entries are copied to `<tmp>/<file version index>/<entry index>`, not `<tmp>/<n>/<safe name>`: the entry path is kept on the `Document` only, so duplicate names, file/directory clashes and over-long names cannot break or redirect a write. Every entry name, directories included, is checked before anything is written.
- A model client error that is neither a bad call nor unavailable (404, 422, ...) still fails the run, wrapped in `ModelCallFailed` whose message is the class and HTTP status only, so no response body reaches the log or `run.error`. `ModelUnavailable` subclasses it.
- `detect_kind` returns `archive` for any zip that is not DOCX or XLSX (AD-44), PPTX included; bytes starting `PK` that do not open as a zip stay `unsupported`.
- `files_processed` counts only file versions whose `open_document()` call succeeded (a zip as one), the interrupted project included, per AD-24 "every file version it opened"; a missing or refused file is not counted. `read_project_documents` reports each open through an `on_open` callback. This replaces the Design Notes "Counts" rule of counting every file version whose reading started.
- Only errors reading from an archive (opening it, listing it, opening or reading an entry, `lzma.LZMAError` included) make it or an entry `unreadable`. Errors creating, writing or reading back files in the temporary directory propagate and fail the run, so a full temp disk never records a project as `no_text`.

## Plan Change Log

- `httpx2` (not `httpx`) in the dev group: `openai` 3.71 is built on `httpx2`, so the classification tests mock its transport.

## Review Triage Log

**Pass 1 (quick):** high 0, medium 2, low 5, false 0, maybe-false 0, plus 1 rejected (no code defect). Patches 3, rejected 5, deferred 0.

| Finding | Verdict | Route | Evidence / action |
|---|---|---|---|
| Corrupt LZMA entry escapes `_ENTRY_ERRORS`, fails every run at that project | medium | patch | Reproduced: damaged LZMA stream raises `_lzma.LZMAError`. Added to `_ENTRY_ERRORS`; test added (`17148ea`). |
| Local temp-dir `OSError` (disk full) recorded `unreadable` → permanent `no_text` | medium | patch | `OSError` caught around `mkdir`/`open("wb")`/`write`/`read_bytes`. Catch narrowed to archive reads; writes propagate; test added. |
| `files_processed` counts file versions whose open failed | low | patch | Story AD-24 says "opened"; counted before reading. `on_open` callback counts after a successful open; tests added. |
| No cap on zip entry count (inodes, memory) | low | rejected | Needs a crafted zip uploaded to Oscar; fix adds a new guard and setting. Reported to the user as a residual risk. |
| Temp dir not checked to be outside the document root | low | rejected | Needs `TMPDIR` set inside `COA_OSCAR_DOCUMENT_ROOT`; fix adds a guard. |
| Bomb test does not distinguish written from declared sizes | low | rejected | Code counts bytes written (`_unpack`); only the test's strength is in question; a lying-size fixture is more than a direct correction. |
| Earlier non-JSON answer lost when a JSON retry then times out | low | rejected | Needs no-JSON then timeout/400 on the correction call; fix adds state to `StructuredLLM`. |
| INV-10 refresh test sets only unread variables | — | rejected | No code defect; the test meets the Verification row; independence is also covered by `test_refresh_imports_no_extraction_code`. |

## Design Notes

- **Zip reading:** for each archive, iterate `infolist()` sorted by filename, skip dirs. Name normalised (`\` → `/`); absolute, drive-letter or any `..` part → whole archive `rejected_archive` (entry documents already read from it are dropped). Copy each entry in chunks into `<tmp>/<n>/<safe name>`, adding to a per-archive byte counter; counter > `MAX_UNZIPPED_BYTES` → `rejected_archive`; one entry > `MAX_FILE_BYTES` → stop writing it, that entry `rejected_file`. Then read written entries: plain zip → `unsupported` (no nesting); entry-level `zipfile`/`RuntimeError`/`OSError` → that entry `unreadable`. Archive with no file entry → one `empty` document for the file version. Corrupt archive → `unreadable`.
- **File size cap:** top-level read is `handle.read(MAX_FILE_BYTES + 1)`; longer → `rejected_file` (zip file versions included).
- **Header:** `=== Document <n>: <file name> / <entry> (<type label>) ===`.
- **Classification:** unavailable = `ModelConnectionError`, `ModelAuthenticationError`, `ModelPermissionDeniedError`, `ModelRateLimitError`, `ModelAPIError`; bad call = `ModelTimeoutError`, `ModelInvalidRequestError`, `ContextOverflowError`. Anything else (404 model not found, 422, bugs) propagates and fails the run, as in story 4.1. Reasons: `"model call timed out"`, `"model call refused: invalid request (HTTP 400)"`, `"model call refused: context too long"`; no response body.
- **Counts:** `files_processed` += file versions of each project whose reading started (a zip is one), the interrupted project included. `projects_pending` = selected − finished (attempt row written, or deleted-mid-run skip), so never-started capped projects and the interrupted one count. A failure before selection writes zeros.
- **Retry:** pending when no attempt, key differs, or (`retry_rejected` and latest status `rejected` at current key) → `retried=True` for that case only.

## Verification

**Commands:**
- `uv run pytest tests/unit tests/integration/test_extract_generate.py tests/integration/test_cli_refresh.py` -- expected: all pass.
- `uv run pytest` -- expected: whole suite passes.
- `uv run ruff check . && uv run ruff format --check . && uv run mypy` -- expected: clean.

**Manual checks:**
- SC-4 release gate (person, after merge, outside the repository): Paris 1 refresh on the local Oscar copy; ask the ILaaS operator for quota and context window and set `COA_EXTRACT_MAX_PROJECTS_PER_RUN`, `COA_EXTRACT_MAX_INPUT_CHARS`; set `COA_LLM_*` and `COA_EXTRACT_DOCUMENT_TYPES=25`; run `coa extract generate` until `projects_pending` is 0, then once with `--retry-rejected`; query that no live project with a readable type 25 file lacks `fr` or `en` in `generated_description`; record runs, rejected projects and any prompt or settings change in the epic's Notes.

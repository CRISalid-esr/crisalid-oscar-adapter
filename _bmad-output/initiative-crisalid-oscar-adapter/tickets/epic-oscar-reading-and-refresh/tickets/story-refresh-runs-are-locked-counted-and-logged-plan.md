---
title: 'Refresh runs are locked, counted and logged'
type: feature
ticket: '3'
created: '2026-12-15'
status: built
baseline_revision: 'af0faf7362808b193613c9d044ed41d0eb8d3855'
route: full
route_source: auto
risk: medium
review: quick
review_source: pinned
lenses_ran: [quick]
review_loop_iteration: 0
context:
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Traces:** E02-REQ-21, E02-REQ-22, E02-REQ-23, E02-REQ-24, SC-2, INV-10, AD-17, AD-18, AD-24, AD-25

**Problem:** Two `coa refresh` runs can overlap, a run leaves no trace of its outcome or counts in the database (SC-2), and logs are console text without a `run_id`.

**Approach:** Migration `0004` adds `coa_internal.run`. `coa refresh` creates a `run_id` at start, binds it in `structlog` contextvars with a JSON renderer, then (after settings and plugin lookup) holds `pg_try_advisory_lock` on one dedicated connection, writes its run row in short transactions of its own, and finishes the row as `succeeded`, `failed` or `skipped`.

## Boundaries & Constraints

**Always:** INV-10 (refresh imports nothing from extraction, never waits on the LLM). Exit codes 0/1/2, log events and write behaviour of stories 2.1 and 2.2 unchanged, except that every line is JSON with `run_id`. E02-REQ-08 holds for schema `coa`: no schema `coa` write before transform returns (the run row is not one). Settings and plugin lookup run before the lock; exit 2 writes no run row and opens no target connection. `run_id` = run row `id`. `error` = exception class and message only. Run-row writes never share a transaction with schema `coa` writes. Schema `coa`, `coa_meta.model_version` and `TARGET_MODEL_VERSION` unchanged (AD-17). `coa_internal` stays unreadable by the CDB role (AD-18).

**Never:** Run commands or lock keys of `coa extract` (E04). Open any Oscar document. Write to the Oscar database or checkout.

## I/O & Edge-Case Matrix

| ID | Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----|----------|--------------|---------------------------|----------------|
| E02-REQ-21, -22 | Lock held | Test holds the `refresh` key on its own connection | Skip logged; one `skipped` row, null totals; Oscar not read; schema `coa` unchanged | Exit 0 |
| E02-REQ-21 | Lock released | A finished run, then another | Second run takes the lock and succeeds | — |
| AD-24 | Stale running row | A `running` refresh row from an earlier start | That row `abandoned`; new row `succeeded` | — |
| E02-REQ-23, SC-2 | Success | Stub refresh on empty target; then edit a project, delete a document, `COA_MAX_DELETE_RATIO=1` | Two `succeeded` rows; first counts every record created; second `project` updated 1, `file_version` deleted 1; totals = sums of `counts` | — |
| AD-24 | Failed before writing | Plugin raises; delete guard trips | `failed` row, `ended_at`, `error` names the class, null totals | Exit 1 |
| AD-24 | Failed while writing | Write fails in the second project tree | `failed` row with counts of phase 1 and first tree only | Exit 1 |
| E02-REQ-24 | Logs | Any run above | Every stdout line parses as JSON and carries the row's `run_id` | — |
| Config | Configuration error | Unknown plugin or missing setting, unreachable target URL | No run row; lines carry a `run_id` | Exit 2 |
| AD-24 | Target unreachable | Valid settings, target unreachable | Oscar not read | Exit 1 |
| AD-18 | CDB reads run | CDB role selects `coa_internal.run` | Permission denied | — |

</frozen-after-approval>

## Code Map

- `src/coa/target/tables.py` -- add `run` Table on `metadata`, schema `COA_INTERNAL`, outside `TARGET_TABLES`; `RUN_STATUSES` tuple.
- `src/coa/target/migrations/versions/0004_run_table.py` (new) -- frozen inline definition like `0003`; no `coa_meta` change, no grant; downgrade drops the table.
- `src/coa/cli.py` -- current flow: settings → `load_plugin` → transform → `create_engine`/`plan_refresh`/`apply_plan`, each failure → `log.error(...)` + `typer.Exit`. Keep events (`invalid setting`, `configuration error`, `unknown plugin`, `plugin load failed`, `transform failed`, `invalid snapshot`, `delete guard`, `database error`, `refresh planned`, `transaction committed`, `refresh succeeded`) and `_counts`. `on_progress` already receives cumulative counts of all seven tables.
- `src/coa/sync/refresh.py` -- read only; `apply_plan` reports cumulative applied counts after each commit.
- `tests/integration/test_cli_refresh.py` -- `Env`, `_run`, `_use_plugin`, `UNREACHABLE`, `EDIT_BETA`/`DELETE_DOCUMENT`. `test_no_target_connection_during_transform` asserts 0 target connections: now 1 (the lock connection) and no schema `coa` row.
- `tests/integration/test_migrations.py:52`, `tests/integration/test_target_tables.py:121` -- head assertion `"0003"` becomes `"0004"`. `test_autogenerate_finds_no_drift` covers the new table (env includes `coa_internal`, excludes the version table).
- `tests/conftest.py` -- `TargetDatabase.cdb_engine()`, `owner_engine()`, `upgrade/downgrade(revision)`.
- `README.md`, `.env.example` -- short note on run table, lock and JSON logs.

## Tasks & Acceptance

**Execution:**
- [x] `src/coa/target/tables.py`, `src/coa/target/migrations/versions/0004_run_table.py` -- run table per tech design: `id uuid pk`, `command text not null`, `institution`, `source_system`, `started_at timestamptz not null`, `ended_at`, `status text not null` + named `CHECK`, `created/updated/deleted/restored integer null`, `counts jsonb not null default '{}'`, `error text null`, index `(command, started_at)` -- AD-24, AD-17.
- [x] `src/coa/cli.py` -- logging setup, `run_id`, lock, run rows, failure recording (Design Notes) -- E02-REQ-21..24, AD-24, AD-25.
- [x] `tests/integration/test_run_table.py` (new) -- head creates table, `CHECK` refuses unknown status, index exists; `model_version` = `TARGET_MODEL_VERSION`; downgrade to `0003` drops it and keeps schema `coa`; CDB select denied -- AD-24, AD-17, AD-18.
- [x] `tests/integration/test_migrations.py`, `tests/integration/test_target_tables.py` -- head `0004`.
- [x] `tests/integration/test_cli_refresh.py` -- every matrix row; `_run` also parses stdout lines as JSON and checks one shared `run_id` equal to the row id; extend the edits test with run-row counts; `open_document` patched to raise during the e2e run -- E02-REQ-24.
- [x] `README.md`, `.env.example` -- run table, skip behaviour, JSON logs.

**Acceptance Criteria:**
- SC-2: WHEN the stub scenario creates, then updates and deletes, the run table shall hold two `succeeded` rows whose `counts` match the target rows written.
- E02-REQ-24: every line `coa refresh` writes to stdout shall parse as one JSON object with `run_id`.
- `uv run ruff check .`, `uv run ruff format --check .` and `uv run mypy` shall pass.

## Implementation Notes

- Added after implementation: a catch-all in `_refresh_locked` logs `refresh failed` and marks the run `failed` for an unexpected exception after transform (test `test_unexpected_error_marks_run_failed`), so no lock-holding run leaves its row `running`.

## Plan Change Log

## Review Triage Log

**Pass 1 (quick lens):** high 0, medium 0, low 5, false 2, maybe-false 0.

| Finding | Verdict | Route | Evidence / action |
|---|---|---|---|
| README says every run past configuration writes a run row; plugin-load failure and unreachable target write none | low | patch | Direct text correction: "each run that reaches the lock writes one row". |
| `test_lock_released_after_run` counts advisory locks of the whole server | low | patch | Query now filters on the current database. |
| Epic wording of E02-REQ-08/-09 ("without writing") contradicted by run-row writes | false | reject | The story settles it: E02-REQ-08 holds for schema `coa`; the run row is not a schema `coa` write. Ticket files are not edited by the build. |
| Tech design diagram, exit-1 list and event list out of step (plugin lookup before lock, `target unreachable`, `refresh failed`) | low | reject | Documentation only, no code defect; plugin lookup before lock is a recorded story decision. Reported to the maintainer. |
| `open_document` patch in the e2e test cannot catch a name imported at load time | low | reject | `coa.cli` does not import `open_document` at all; a stronger guard adds machinery for a case not shown to occur. |
| Lost target during apply: second `database error` line with `applied={}`, row left `running` | low | reject | Design Notes accept that a failed run-row write logs `database error` and exits 1; the next run marks the row `abandoned`. |
| First tree fails with no prior commit → null totals instead of zeros | false | reject | Story: "IF a refresh fails before its first commit to schema `coa`, … null totals". Code matches. |

## Design Notes

**Flow in `refresh()`:**

```python
run_id = uuid4(); _configure_logging(); clear_contextvars(); bind_contextvars(run_id=str(run_id))
# settings, load_plugin: unchanged (exit 2 / exit 1, no connection)
engine = create_engine(url, poolclass=NullPool)            # ArgumentError → exit 1 (kept)
lock = engine.connect().execution_options(isolation_level="AUTOCOMMIT")  # error → "target unreachable", exit 1
if not lock.scalar(select(func.pg_try_advisory_lock(REFRESH_LOCK_KEY))):
    insert skipped row; log.info("refresh skipped"); exit 0
with engine.begin(): abandon older running refresh rows; insert running row
try transform → plan → apply   # each failure: _finish(failed, error, applied) then exit 1
_finish(succeeded, counts); finally pg_advisory_unlock, close lock, dispose engine
```

- `REFRESH_LOCK_KEY: Final = 7165052435824993906` (`b"coa:refr"` as a big-endian int), module constant in `coa.cli`.
- Lock connection in `AUTOCOMMIT`, so the session lock is not held inside an idle transaction; run-row writes use `engine.begin()` on fresh connections (NullPool), their own transactions.
- `_finish(status, applied, error)`: `ended_at = now()`, `counts = _counts(applied)`, totals = sums when `applied` is non-empty, else totals null and `counts = {}`. `error = f"{type(e).__name__}: {msg}"`, msg from `error.orig` for `SQLAlchemyError` as now.
- Abandoned rows keep `ended_at` null: COA does not know when they stopped.
- A failure while writing the run row itself (for example `0004` not applied) logs `database error` and exits 1.
- `_configure_logging()`: `merge_contextvars`, `add_log_level`, `TimeStamper(fmt="iso", utc=True)`, `JSONRenderer()`, `PrintLoggerFactory()` (stdout at call time, so `CliRunner` captures it), `cache_logger_on_first_use=False`.

## Verification

**Commands:**
- `uv run ruff check . && uv run ruff format --check . && uv run mypy` -- expected: clean
- `uv run pytest tests/integration/test_run_table.py tests/integration/test_cli_refresh.py tests/integration/test_migrations.py tests/integration/test_target_tables.py` -- expected: all pass
- `uv run pytest` -- expected: all pass

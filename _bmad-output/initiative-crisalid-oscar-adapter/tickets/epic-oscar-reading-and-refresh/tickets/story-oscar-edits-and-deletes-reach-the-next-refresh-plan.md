---
title: 'Oscar edits and deletes reach the next refresh'
type: feature
ticket: '2'
created: '2026-12-15'
status: built
baseline_revision: '493c29de76ce1d22d205a12754eb073f0f4f44ad'
route: full
route_source: auto
risk: high
review: quick
review_source: pinned
lenses_ran: [quick]
review_loop_iteration: 0
context:
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Traces:** E02-REQ-12, E02-REQ-13, E02-REQ-14, E02-REQ-15, E02-REQ-17, E02-REQ-19, E02-REQ-20, INV-7, INV-8, SC-2

**Problem:** `plan_refresh` plans every record as a creation, so a second `coa refresh` on a filled target fails on the unique `(source_system, source_key)` pair, and Oscar edits and deletes never reach the target.

**Approach:** `plan_refresh` reads the stored keys, fingerprints and `deleted_at` of `COA_SOURCE_SYSTEM`, classifies each record as created, updated, restored, unchanged or deleted, and runs the per-table delete guard before any write. `apply_plan` writes updates and restorations inside the existing phase 1 and phase 2 transactions, then all soft deletions in one phase 3 transaction.

## Boundaries & Constraints

**Always:** INV-7 (soft delete only: phase 3 sets `deleted_at` and `updated_at`; no `DELETE` statement). INV-8 (identity is `(source_system, source_key)`; compare only rows of `COA_SOURCE_SYSTEM`). `updated_at` = transaction time, written only on creation, update, restoration and soft deletion (AD-4, AD-19). AD-21 snapshot checks run before reading stored rows, and the delete guard before phase 1. Keep the seam signatures of `plan_refresh`, `apply_plan`, `RefreshPlan.planned`, `TableCounts`. Exit codes 0/1/2 unchanged.

**Never:** Touch rows of another `source_system`. Change schema `coa`, migrations or `TARGET_MODEL_VERSION`. Run lock, run table, migration `0004`, `run_id` or JSON log chain (story 2.3). Write to or modify the Oscar database or checkout.

## I/O & Edge-Case Matrix

| ID | Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----|----------|--------------|---------------------------|----------------|
| E02-REQ-12, -15 | Unchanged rerun | Same snapshot twice | Second run plans and writes nothing; every `updated_at` unchanged | — |
| E02-REQ-12, -15 | Edit | One record's value changed | That row has the new values and fingerprint, newer `updated_at`, same `created_at`; others unchanged; `updated` = 1 | — |
| E02-REQ-13, INV-7 | Deletion | Live key missing from snapshot | Row kept, `deleted_at` = `updated_at` = phase 3 transaction time; `deleted` = 1 | — |
| E02-REQ-13 | Still missing | Soft-deleted key still missing | No write | — |
| E02-REQ-14 | Restoration | Soft-deleted key back, possibly with new values | `deleted_at` null, new values and fingerprint, newer `updated_at`; `restored` = 1, not `updated` | — |
| INV-8 | Other source system | Rows with another `source_system` | Never read as stored, never updated or deleted | — |
| E02-REQ-17 | Guard trips | A table's deletions / live rows > `COA_MAX_DELETE_RATIO` (default 0.2) | `DeleteGuardError` from `plan_refresh`; CLI exit 1, logs each table's ratio; nothing written | Exit 1 |
| E02-REQ-17 | Guard limit | Ratio equal to the max; or table with no live rows | Proceeds | — |
| E02-REQ-19, -20 | Later tree fails | Deletions planned; DB error in 2nd tree | Phase 1 and 1st tree committed; 2nd tree rolled back; no `deleted_at` set | Exit 1 |

</frozen-after-approval>

## Code Map

- `src/coa/sync/refresh.py` -- only real change. Keep `_check_unique`, `_check_references`, `_roots`, `_check_cross_tree`, `_row`, tree grouping. Replace `_Transaction.inserts` by per-table write sets; `plan_refresh` uses `conn`/`max_delete_ratio` (drop the `del`); `apply_plan` adds updates/restorations and phase 3. Update module docstring.
- `src/coa/sync/__init__.py` -- export `DeleteGuardError`.
- `src/coa/cli.py` -- catch `DeleteGuardError` beside `InvalidSnapshotError`: log `delete guard` with `ratios` and `max_delete_ratio`, exit 1. Module docstring lists the delete guard under exit 1.
- `src/coa/target/tables.py` -- read only: bookkeeping columns, `updated_at`/`created_at` server default `now()`, FKs deferrable (soft-deleted rows stay referenced, no FK issue).
- `tests/unit/test_snapshot_checks.py` -- invalid-snapshot tests keep `NO_CONN` (checks run before any read); the two planned-count tests (lines ~31, ~44) move to the integration file, as they now read stored rows.
- `tests/integration/test_apply_plan.py` -- replace `NO_CONN` with a real connection from the fixture engine.
- `tests/integration/test_cli_refresh.py` -- `Env` helper; fixture rows editable through `env.oscar.execute(...)` as admin; `COA_MAX_DELETE_RATIO` is cleared by the fixture.
- `tests/snapshots.py` -- `two_tree_snapshot`; derive edited/shrunk variants with `dataclasses.replace` / `model_copy`.

## Tasks & Acceptance

**Execution:**
- [x] `src/coa/sync/refresh.py` -- `DeleteGuardError(ValueError)` with `ratios: dict[str, float]`; stored-row read; classification; guard; write sets; phase 3 -- E02-REQ-12..15, -17, -19, -20, AD-19, AD-21.
- [x] `src/coa/sync/__init__.py`, `src/coa/cli.py` -- export and CLI handling as in Code Map -- E02-REQ-17.
- [x] `tests/integration/test_plan_refresh.py` (new) -- against a migrated target: planned counts on empty target (moved tests), unchanged rerun plans nothing, edit/delete/restore classification, still-missing no-op, other `source_system` ignored, guard trips (ratios reported), guard at exact ratio and on table with no live rows passes, `DeleteGuardError` raised before any write -- matrix rows.
- [x] `tests/integration/test_apply_plan.py` -- real `conn`; second apply: edit + delete + restore, checking `updated_at`/`created_at`/`deleted_at` and counts per phase (phase 3 last in `on_progress`); 2nd-tree failure with planned deletions sets no `deleted_at` -- E02-REQ-15, -19, -20.
- [x] `tests/integration/test_cli_refresh.py` -- e2e with the stub: run 1; edit `project` 2 label and delete `contractdocument` 1 in Oscar, run 2 with `COA_MAX_DELETE_RATIO=1` → one update, one `deleted_at`, other rows keep `updated_at`; re-insert the document, run 3 → `deleted_at` cleared; guard with default ratio (edit + document delete) exits 1, output names `DeleteGuardError` and `file_version`, target unchanged -- SC-2, AD-27.

**Acceptance Criteria:**
- SC-2: WHEN Oscar rows are edited, deleted and restored between stub refreshes, the next `coa refresh` shall show each as an update, a set `deleted_at`, and a cleared `deleted_at`.
- E02-REQ-19: `apply_plan` shall open the phase 3 transaction only after every phase 1 and phase 2 transaction has committed.
- INV-7: `coa.sync` shall issue no SQL `DELETE` on schema `coa`.
- `uv run ruff check .`, `uv run ruff format --check .` and `uv run mypy` shall pass.

## Implementation Notes

- Besides the two planned-count tests, the two valid-snapshot tests of `tests/unit/test_snapshot_checks.py` (`same_source_key_in_two_types_is_accepted`, `funding_of_an_ancestor_in_the_same_tree_is_accepted`) also moved to `tests/integration/test_plan_refresh.py`: a valid snapshot now reaches the stored-row read, so `NO_CONN` no longer fits.
- `DeleteGuardError.ratios` lists every table with live rows, offending or not; the message names only the offending tables.

## Plan Change Log

## Review Triage Log

**Pass 1 (quick lens):** high 0, medium 1, low 3, false 0, maybe-false 0.

| Finding | Verdict | Route | Evidence / action |
|---|---|---|---|
| `refresh.py` phase 3: `source_key.in_(keys)` binds one parameter per key | medium | patch | SQLAlchemy expands `IN` into one bind per key; psycopg 3 binds server side, and PostgreSQL caps a statement at 65535 parameters. A mass deletion run with `COA_MAX_DELETE_RATIO=1` on a large table would fail. Now one array parameter with `= ANY(...)`. |
| `cli.py`: a read error in `plan_refresh` is logged as `write failed` | low | patch | `plan_refresh` now reads the target inside the `try` whose `SQLAlchemyError` branch logs `write failed`. Direct fix: neutral event name. |
| `apply_plan`: applied counts come from the plan, not `rowcount` | low | reject | They differ only if another writer changes the target between plan and apply. Nothing in this story shows that happening, and story 2.3's run lock rules it out. The fix would add `rowcount` handling to guard against state never shown to occur. |
| Tests assert strict `>` on `updated_at` across transactions | low | reject | Each assertion compares `now()` of separate, sequential transactions, which always differ by more than a microsecond in practice. Negligible flakiness, and the fix would weaken the assertions. |

## Design Notes

**Stored rows:** per table, `select source_key, fingerprint, deleted_at is not null as deleted where source_system = :ss`. For each snapshot record: key absent → created; stored deleted → restored (always written, even with an equal fingerprint); stored live and fingerprint differs → updated; else unchanged. Stored live keys absent from the snapshot → deleted. Rows already soft-deleted and still absent → nothing.

**Guard:** per table, `live = count(stored live)`; skip when `live == 0`; `ratio = deleted / live`; collect every table's ratio; raise `DeleteGuardError` when any `ratio > max_delete_ratio`, message listing the offending tables.

**Write sets** (simplest shape, one loop in `apply_plan`):

```python
@dataclass(frozen=True)
class _Writes:
    table: Table
    created: _Rows = ()
    updated: _Rows = ()
    restored: _Rows = ()
    deleted: tuple[str, ...] = ()
```

Phase 1 and each tree hold `_Writes` with created/updated/restored; phase 3 one `_Writes` per table with `deleted`, in reverse dependency order (FKs are deferred, order is cosmetic). `RefreshPlan` keeps `source_system` privately for the phase 3 `WHERE`. A tree with no write opens no transaction (unchanged rule).

**Statements:** updates and restorations share one executemany per table: `table.update().where(source_system == bindparam("b_source_system"), source_key == bindparam("b_source_key")).values(updated_at=func.now(), deleted_at=None)` with row dicts plus the two `b_` keys. Phase 3: `update().where(source_system == ss, source_key.in_(keys), deleted_at.is_(None)).values(deleted_at=func.now(), updated_at=func.now())`. `now()` is the transaction time, matching the creation default.

**Counts:** `planned` and applied carry created/updated/restored/deleted per table; `on_progress` fires after each committed transaction, phase 3 included.

## Verification

**Commands:**
- `uv run ruff check . && uv run ruff format --check . && uv run mypy` -- expected: clean
- `uv run pytest tests/unit tests/integration/test_plan_refresh.py tests/integration/test_apply_plan.py tests/integration/test_cli_refresh.py` -- expected: all pass
- `uv run pytest` -- expected: all pass

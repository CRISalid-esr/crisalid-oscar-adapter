---
id: 3
type: story
title: "Refresh runs are locked, counted and logged"
parent: epic-oscar-reading-and-refresh
covers: [E02-REQ-21, E02-REQ-22, E02-REQ-23, E02-REQ-24]
okrs: [SC-2]
invariants: [INV-10]
context: [_bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md, _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md]
after: [2]
refined: true
hitl: false
risk: medium
---

# Refresh runs are locked, counted and logged

## Description

Migration `0004` adds `coa_internal.run`. Each `coa refresh` from stories 2.1 and 2.2 now holds its advisory lock, writes one run row with its counts, and logs `structlog` JSON lines carrying `run_id`. The end-to-end test of this story proves the epic's Done when.

## Requirements

- **AD-24 — Run table:** Migration `0004` shall create `coa_internal.run` with the columns, status `CHECK` and `(command, started_at)` index of the epic tech design.
- **AD-17 — Contract unchanged:** Migration `0004` shall leave schema `coa`, `coa_meta.model_version` and `TARGET_MODEL_VERSION` unchanged.
- **AD-18 — CDB kept out:** IF the `COA_CDB_ROLE` role selects from `coa_internal.run`, THEN PostgreSQL shall refuse the statement.
- **E02-REQ-21 — Run lock:** `coa refresh` shall hold `pg_try_advisory_lock` on the fixed `refresh` key, on one dedicated connection, from before its run row until exit.
- **AD-25 — Lock key per command:** `coa.cli` shall declare the `refresh` lock key as one fixed `bigint` constant.
- **AD-24 — Target unreachable:** IF `coa refresh` cannot open its lock connection, THEN `coa refresh` shall exit with code 1 without reading Oscar.
- **E02-REQ-22 — Concurrent run skipped:** IF another `coa refresh` holds the lock, THEN `coa refresh` shall log the skip.
- **E02-REQ-22 — Skipped row:** IF another `coa refresh` holds the lock, THEN `coa refresh` shall insert a `skipped` run row with null counts.
- **E02-REQ-22 — Skip exit:** IF another `coa refresh` holds the lock, THEN `coa refresh` shall exit with code 0 without reading Oscar.
- **AD-24 — Abandoned runs:** WHEN `coa refresh` takes the lock, `coa refresh` shall set every older `running` row of command `refresh` to `abandoned`.
- **E02-REQ-23 — Running row:** WHEN `coa refresh` takes the lock, `coa refresh` shall commit one `running` row with command, institution, source system and start time.
- **E02-REQ-23 (SC-2) — Succeeded row:** WHEN a refresh succeeds, `coa refresh` shall set its row to `succeeded` with end time, per-table `counts` and created, updated, deleted and restored totals.
- **AD-24 — Failed before writing:** IF a refresh fails before its first commit to schema `coa`, THEN `coa refresh` shall mark its row `failed` with end time, `error`, null totals.
- **AD-24 — Failed while writing:** IF a refresh fails after a commit to schema `coa`, THEN `coa refresh` shall record the applied counts, not the planned counts, on its `failed` row.
- **AD-24 — Error text:** `coa refresh` shall write as `error` the exception class and message only.
- **AD-24 — Own transactions:** `coa refresh` shall write its run row in transactions separate from every schema `coa` write.
- **E02-REQ-24 — JSON logs:** `coa refresh` shall write each log line to stdout as one JSON object.
- **E02-REQ-24 — Run id:** `coa refresh` shall carry one `run_id` on every log line, equal to the `id` of its run row when one exists.
- **E02-REQ-24 — No document content:** `coa refresh` shall open no Oscar document.
- **Configuration errors:** IF `coa refresh` exits with code 2, THEN `coa refresh` shall have opened no connection to the intermediate database.

## Invariants & Boundaries

- Binding invariants: `INV-10` (refresh never waits on the LLM)
- Must not change: the exit codes, log events and write behaviour of stories 2.1 and 2.2, except that every line becomes JSON with `run_id`.
- Must not change: E02-REQ-08 still holds for schema `coa`; the run row is not a write to schema `coa`.
- Out of this story: run commands and lock keys of `coa extract` (E04).

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| AD-24, AD-17 | `alembic upgrade head`, then downgrade to `0003` | Table, `CHECK` and index exist; `model_version` unchanged; downgrade drops the table; autogenerate finds no drift | Migration test |
| AD-18 | CDB role selects from `coa_internal.run` | Permission denied | Integration test |
| E02-REQ-21, -22 | Test holds the `refresh` key on its own connection, then runs `coa refresh` | Exit 0; skip logged; one `skipped` row with null counts; Oscar not read; schema `coa` unchanged | CLI test |
| E02-REQ-21 | Lock released after a run | The next run takes the lock and succeeds | CLI test |
| AD-24 | A `running` refresh row from an earlier start | That row becomes `abandoned`; the new row `succeeded` | CLI test |
| E02-REQ-23 (SC-2) | Stub refresh on empty target; then edit a project, delete a document and run with `COA_MAX_DELETE_RATIO=1` | Two `succeeded` rows; the first counts every stub record created; the second counts `project` updated 1 and `file_version` deleted 1; totals match `counts` | End-to-end CLI test |
| AD-24 | Plugin raises; delete guard trips | Exit 1; `failed` row with `error` naming the exception class; null totals | CLI test |
| AD-24 | Write fails in the second project tree | Exit 1; `failed` row counts phase 1 and the first tree only | CLI test |
| E02-REQ-24 | Any run above | Every stdout line parses as JSON and carries the row's `run_id` | CLI test |
| Configuration errors | Unknown plugin, or a missing setting, with an unreachable target URL | Exit 2; no run row; lines carry a `run_id` | CLI test |
| AD-24 | Valid settings, target unreachable | Exit 1; Oscar not read | CLI test |

Verify: `uv run pytest` runs the stub scenario (create, then update and delete) and shows two `succeeded` run rows whose counts match the target rows, while a run started under a held lock exits 0 with a `skipped` row.

## References

- parent — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/epic-oscar-reading-and-refresh.md, sections Requirements, Done when
- architecture — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md, sections Story seam contracts (CLI contract), Data schema and migrations, Component and state flows, AD-24, AD-25
- architecture — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md, sections AD-17, AD-18
- architecture — _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md, sections AD-5, Consistency conventions (Logging)

## Notes

- Decision (2026-12-15): Risk medium: a broken lock lets two refreshes collide on the unique keys without corrupting data, and wrong counts mislead freshness monitoring (SC-2).
- Decision (2026-12-15): Settings and plugin lookup run before the lock, as in story 2.1; a configuration error exits 2 and writes no run row. This departs from the order in the tech design's sequence diagram, which no AD rule fixes.
- Decision (2026-12-15): `coa refresh` creates `run_id` when it starts, before reading settings, and reuses it as the run row's `id`, so lines before the lock also carry it.

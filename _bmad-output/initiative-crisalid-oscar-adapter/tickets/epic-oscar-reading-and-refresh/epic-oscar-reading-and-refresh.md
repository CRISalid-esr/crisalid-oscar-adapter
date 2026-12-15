---
type: epic
title: "Oscar reading and refresh"
parent: initiative-crisalid-oscar-adapter
covers: [E02]
okrs: [SC-2, SC-3]
invariants: [INV-1, INV-2, INV-5, INV-6, INV-7, INV-8, INV-10]
sources:
  - _bmad-output/initiative-crisalid-oscar-adapter/initiative-crisalid-oscar-adapter.md
  - _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md
companions:
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md
after: [epic-target-model]
refined: true
status: done
risk: high
---

# Oscar reading and refresh

## Description

`coa refresh` loads the institution plugin named in configuration through the `coa.institutions` entry point, gives it a read-only SQLAlchemy model of the Oscar tables, fingerprints the target records it returns, and writes creations, updates, soft deletes and file version records to the target tables. A run lock and a run-table row wrap each run. A test-only stub plugin proves it end to end (spine AD-2, AD-3, AD-4, AD-5, AD-7, AD-8).

## Outcome

An institution IT developer gets reading, change detection and refresh for free, and Oscar creations, updates and hard deletes reach the intermediate database at the next scheduled refresh.

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Stories |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SC-2 | Configurable freshness | None | Creations, updates and deletions reach the intermediate database at the next refresh, at the interval the institution sets | Not set (brief) | Not set (brief) | Run table counts per `coa refresh` | 2.2, 2.3 |
| SC-3 | Nothing institution-specific in the common code | None | Stub second institution plugin runs in CI; review finds no institution convention in `coa` | Not set (brief) | Not set (brief) | CI job on every change | 2.1 |

## Invariants

Bound by the initiative's INV-1, INV-2, INV-5, INV-6, INV-7, INV-8 and INV-10.

## Requirements

- **E02-REQ-01 — Oscar read model:** `coa.oscar` shall provide read-only SQLAlchemy 2 mapped classes for the Oscar tables plugins use, taken from the Doctrine entities (AD-8).
- **E02-REQ-02 — Read-only transactions:** `coa.oscar` shall open every Oscar transaction as `READ ONLY` (INV-1, AD-7).
- **E02-REQ-03 — Oscar time zone:** `coa.oscar` shall read each Oscar `timestamp` without time zone as local time in `COA_OSCAR_TIMEZONE`, default `Europe/Paris` (E01 AD-13).
- **E02-REQ-04 — File access:** `coa.oscar` shall open attached files in read mode only, by `source_path` under the Oscar document root, and refuse paths leaving it (AD-7).
- **E02-REQ-05 — Plugin interface:** `coa.plugins` shall define a transformation interface that receives an Oscar read-model session and returns target records (AD-8).
- **E02-REQ-06 — Plugin loading:** `coa refresh` shall load the plugin named in configuration from the `coa.institutions` entry-point group (AD-2, INV-6).
- **E02-REQ-07 — Unknown plugin:** IF no installed plugin has the configured name, THEN `coa refresh` shall exit non-zero, naming it, before reading Oscar.
- **E02-REQ-08 — Transform first:** `coa refresh` shall obtain every target record from the plugin before its first write to schema `coa`. The run row in `coa_internal` is not such a write.
- **E02-REQ-09 — Plugin failure:** IF the plugin raises an error, THEN `coa refresh` shall log it and exit non-zero without writing to schema `coa`.
- **E02-REQ-10 — Duplicate keys:** IF the plugin returns two records of one type with the same `source_key`, THEN `coa refresh` shall exit non-zero without writing (INV-8).
- **E02-REQ-11 — Fingerprint:** `coa.sync` shall fingerprint each record as the SHA-256 of its canonical JSON form, with sorted keys and no bookkeeping fields (AD-3).
- **E02-REQ-12 — Change classes:** Within its source system, `coa.sync` shall treat a new key as a creation, a changed fingerprint as an update, a missing key as a deletion.
- **E02-REQ-13 — Soft delete:** WHEN a live record leaves the snapshot, `coa.sync` shall set its `deleted_at` and keep the row (INV-7).
- **E02-REQ-14 — Restore:** WHEN a soft-deleted record returns to the snapshot, `coa.sync` shall clear its `deleted_at` (AD-4).
- **E02-REQ-15 — Real changes only:** `coa.sync` shall set `updated_at` only when it writes a new fingerprint, a deletion or a restoration (AD-4).
- **E02-REQ-16 — Source system:** `coa.sync` shall write `COA_SOURCE_SYSTEM` as `source_system` on every row it writes (E01 AD-16).
- **E02-REQ-17 — Delete guard:** IF the deletions of a refresh exceed `COA_MAX_DELETE_RATIO`, default 0.2, of the stored live rows, THEN `coa refresh` shall fail without writing (AD-3).
- **E02-REQ-18 — Project transactions:** `coa refresh` shall write each project with its dependent records in one transaction, with referenced persons and organisations written no later (E01 AD-12).
- **E02-REQ-19 — Deletions last:** `coa refresh` shall apply deletions only after every project write succeeds.
- **E02-REQ-20 — Write failure:** IF a write fails, THEN `coa refresh` shall keep committed projects, apply no deletions, and exit non-zero.
- **E02-REQ-21 — Run lock:** `coa refresh` shall hold its own PostgreSQL advisory lock in the intermediate database for the whole run (AD-5).
- **E02-REQ-22 — Concurrent run:** IF another `coa refresh` holds the lock, THEN `coa refresh` shall log the skip and exit with code 0 (AD-5).
- **E02-REQ-23 — Run table:** Each `coa refresh` run shall write one `coa_internal` run row with command, start, end, status, and created, updated and deleted counts (SC-2).
- **E02-REQ-24 — Logs:** `coa refresh` shall log `structlog` JSON to stdout, with `run_id` on every line and no document content.
- **E02-REQ-25 — Stub plugin:** A test-only stub plugin shall install as a separate package and run `coa refresh` end to end in CI against the fixture Oscar schema (SC-3, INV-6).
- **E02-REQ-26 — Fixture schema:** `tests/fixtures/oscar_schema.sql` shall hold only the tables and columns `coa.oscar` maps, taken from the Doctrine entities.

## Done when

- With the stub plugin against the fixture Oscar schema, a created, an updated and a deleted Oscar row each show as a creation, an update and a `deleted_at` row after `coa refresh`, and the run table counts them (SC-2, INV-7).
- A refresh whose deletions exceed `COA_MAX_DELETE_RATIO` fails without writing.
- A second concurrent `coa refresh` logs the skip and exits 0; a failed run exits non-zero.
- Every Oscar transaction is `READ ONLY` under a `SELECT`-only role, shown by a test (INV-1).
- The stub plugin installs as a separate package and loads by name without changes to `coa` (INV-6).

## Boundaries

- Non-goal: Paris 1 scope rules and mapping; epic-paris1-plugin owns them.
- Non-goal: LLM calls and extraction columns (INV-10).
- Touch point: stub plugin — handed to epic-paris1-plugin, which runs it in CI as a second institution.
- Touch point: read-only Oscar file access under `paths.document_oscar` — handed to epic-llm-extraction.

## References

- parent — _bmad-output/initiative-crisalid-oscar-adapter/initiative-crisalid-oscar-adapter.md, section Capabilities
- architecture — _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md, sections AD-2, AD-3, AD-4, AD-5, AD-7, AD-8, Design paradigm and boundaries, Consistency conventions
- architecture — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md, sections Story seam contracts, AD-12, AD-13, AD-16, Spine impact and deferred

## Notes

- Assumption: The core read model maps `activity`, `project`, `person`, `organization`, `activityperson`, `projectmember`, `activityorganization`, `projectpartner`, `user_role`, `organizationrole`, `organizationtype`, `activitytype`, `contractdocument`, `typedocument`, `currency`, `workpackage`, `workpackageperson`, `discipline`, `activity_discipline` and `project_discipline`; E03 and E04 extend it.
- Assumption: Settings are `COA_OSCAR_DATABASE_URL`, `COA_INSTITUTION` (plugin name), `COA_OSCAR_DOCUMENT_ROOT` (Oscar `paths.document_oscar`), `COA_OSCAR_TIMEZONE`, `COA_SOURCE_SYSTEM` and `COA_MAX_DELETE_RATIO`.
- Assumption: The delete guard compares each target table's deletions with that table's live rows of the source system.
- Decision (2026-12-15): Requirements committed with `refined: false`; an epic tech design with Winston settles the plugin interface, Oscar read model, fingerprint form, write order and run table before slicing. Draft split: stub records reach the target tables; edits and deletes reach the next refresh; runs locked, counted and logged.
- Decision (2026-12-15): Epic tech design final (AD-19 to AD-27): project tree as write unit, plugin factory returning `TargetSnapshot`, pre-write snapshot checks, canonical fingerprint form, run table `coa_internal.run`. Ready for slicing.
- Decision (2026-12-15): Epic refined; requirements and tech design settle behaviour, no epic PRD. Sliced into three stories in one code lane, each after the previous: stub records reach the target tables (2.1), edits and deletes reach the next refresh (2.2), runs locked, counted and logged (2.3).
- Decision (2026-12-15): Story 2.1 kept whole; splitting the Oscar read model, fixture schema and file access into their own story was declined, since that story would show no outcome end to end. E02-REQ-04 file access rides with 2.1 under the read-only Oscar theme (AD-7).
- Decision (2026-12-15): Stories stay thin entries with `refine = true`, detailed at pickup, as in epic 1.
- Decision (2026-12-15): Epic closed after a closure check: Done when, E02-REQ-01 to E02-REQ-26, invariants and AD-19 to AD-27 met by code and tests (241 passed), ruff and mypy clean. Retrospective skipped. Known test gaps accepted: the concurrent-run test holds the lock from a plain connection, creation after the first refresh is covered by classification tests only, and log content is not checked directly.

---
id: 1
type: story
title: "Stub records reach the target tables"
parent: epic-oscar-reading-and-refresh
covers: [E02-REQ-01, E02-REQ-02, E02-REQ-03, E02-REQ-04, E02-REQ-05, E02-REQ-06, E02-REQ-07, E02-REQ-08, E02-REQ-09, E02-REQ-10, E02-REQ-11, E02-REQ-16, E02-REQ-18, E02-REQ-25, E02-REQ-26]
okrs: [SC-3]
invariants: [INV-1, INV-2, INV-5, INV-6, INV-8]
context: [_bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md, _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md, _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md]
after: [epic-target-model]
refined: true
hitl: false
risk: high
---

# Stub records reach the target tables

## Description

`coa refresh` loads the stub plugin by name, reads the fixture Oscar schema in one read-only transaction, checks the snapshot, and writes every stub record into an empty target as a creation. This is the first end-to-end path of the epic; story 2.2 adds updates and deletions, and story 2.3 adds the run lock, run row and JSON logs.

## Requirements

- **E02-REQ-01 — Oscar read model:** `coa.oscar` shall provide SQLAlchemy 2 mapped classes, with view-only relationships, for the epic's core Oscar tables, taken from the Doctrine entities.
- **E02-REQ-02 — Read-only transaction:** `oscar_session()` shall open one `REPEATABLE READ READ ONLY` transaction that lasts the whole `transform` call.
- **E02-REQ-02 — Write refused:** IF code issues an `INSERT` through `oscar_session()`, THEN PostgreSQL shall reject the statement.
- **E02-REQ-03 — Oscar time zone:** `coa.oscar` shall return each Oscar `timestamp` without time zone as an aware `datetime` in `COA_OSCAR_TIMEZONE`, default `Europe/Paris`.
- **E02-REQ-04 — File access:** `open_document` shall open the file at `source_path` under `COA_OSCAR_DOCUMENT_ROOT` in mode `rb`.
- **E02-REQ-04 — Path escape:** IF `source_path` resolves outside the resolved document root, symbolic links included, THEN `open_document` shall raise without opening a file.
- **E02-REQ-05 — Plugin interface:** `coa.plugins` shall define `InstitutionPlugin`, whose `transform` receives an Oscar read-model session and returns one `TargetSnapshot`.
- **E02-REQ-06 — Plugin loading:** `coa refresh` shall call once the zero-argument factory registered as `COA_INSTITUTION` in the `coa.institutions` entry-point group.
- **E02-REQ-07 — Unknown plugin:** IF no installed entry point has the name in `COA_INSTITUTION`, THEN `coa refresh` shall exit with code 2, naming it, before opening an Oscar session.
- **CLI contract — Missing setting:** IF a required setting of `coa refresh` is missing, THEN `coa refresh` shall exit with code 2, naming the setting.
- **CLI contract — No CDB role needed:** `coa refresh` shall run with `COA_CDB_ROLE` unset.
- **E02-REQ-08 — Transform first:** `coa refresh` shall obtain the complete `TargetSnapshot` before its first write to the intermediate database.
- **E02-REQ-09 — Plugin error logged:** IF `transform` raises, THEN `coa refresh` shall log the exception class and message.
- **E02-REQ-09 — Plugin failure:** IF `transform` raises, THEN `coa refresh` shall exit with code 1 with no row written to schema `coa`.
- **E02-REQ-10 — Duplicate keys:** IF the snapshot holds two records of one type with one `source_key`, THEN `coa refresh` shall exit with code 1 before any write.
- **AD-21 — Dangling key:** IF a `*_key` names no record of the referenced type in the snapshot, THEN `coa refresh` shall exit with code 1 before any write.
- **AD-21 — Parent cycle:** IF `project.parent_key` or `organisation.parent_key` forms a cycle, THEN `coa refresh` shall exit with code 1 before any write.
- **AD-21 — Cross-tree funding:** IF a row's `funding_key` names a funding in another project tree than the row's project, THEN `coa refresh` shall exit with code 1 before any write.
- **E02-REQ-11 — Fingerprint:** `coa.sync` shall write as `fingerprint` the lowercase hex SHA-256 of the record's canonical JSON form, as AD-22 defines it.
- **AD-22 — Canonical values:** `coa.sync` shall write the canonical form's values to the target row: datetimes in UTC, `identifiers` and `subjects` sorted.
- **E02-REQ-16 — Source system:** `coa.sync` shall write `COA_SOURCE_SYSTEM` as `source_system` on every row it creates.
- **E02-REQ-18 — Persons and organisations first:** `coa.sync` shall commit all organisation and person creations in one transaction before the first project tree.
- **E02-REQ-18 — Project tree transaction:** `coa.sync` shall write each project tree with its funding, participation, organisation role and file version rows in one transaction.
- **AD-19 — Tree order:** `coa.sync` shall commit project trees in `source_key` order of their root project.
- **E02-REQ-25 (SC-3) — Stub package:** The `coa_stub` package shall install from `tests/plugins/stub/` with its own `pyproject.toml` and register entry point `stub`.
- **E02-REQ-25 (SC-3) — Stub in CI:** CI shall run `coa refresh` with `COA_INSTITUTION=stub` against the fixture Oscar schema on every change.
- **E02-REQ-26 — Fixture schema:** A test shall fail when `tests/fixtures/oscar_schema.sql` and the mapped classes differ in any table or column.

## Invariants & Boundaries

- Binding invariants: `INV-1` (Oscar read only), `INV-2` (Oscar unchanged), `INV-5` (generic common code), `INV-6` (private logic without fork), `INV-8` (stable identity)
- Must not change: schema `coa`, `TARGET_MODEL_VERSION`, migrations `0001` to `0003`, and the CDB grants of epic 1.
- Must not change: `TargetSettings` keeps `cdb_role`, and the migrations keep reading it.
- Out of this story: updates, soft deletes, restorations and the delete guard (story 2.2); run lock, run table, `run_id` and JSON logs (story 2.3).

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E02-REQ-25, -16, -11, -18 | `COA_INSTITUTION=stub`, empty target, fixture Oscar schema | Exit 0; every stub record is a row of its table with `COA_SOURCE_SYSTEM` and a 64-char fingerprint | End-to-end test in CI |
| E02-REQ-11, AD-22 | Two records equal except list order or time zone offset | Same fingerprint | Unit test |
| E02-REQ-02 | `SELECT`-only role, `oscar_session()` | `transaction_read_only` is `on`; `INSERT` fails | Integration test |
| E02-REQ-03 | Oscar `timestamp` `2026-07-01 12:00` | `2026-07-01 12:00+02:00` | Integration test |
| E02-REQ-04 | `source_path` with `../` or a symlink leaving the root | Raises; no file opened | Unit test |
| E02-REQ-07 | `COA_INSTITUTION=nope` | Exit 2, message names `nope`, no Oscar connection | CLI test |
| CLI contract | `COA_SOURCE_SYSTEM` unset; `COA_CDB_ROLE` unset | Exit 2 naming the setting; second case runs | CLI test |
| E02-REQ-09 | Plugin raising `RuntimeError` | Exit 1; error logged; schema `coa` empty | CLI test |
| E02-REQ-10, AD-21 | Duplicate key; dangling key; parent cycle; cross-tree funding | Exit 1 each; schema `coa` empty | Unit and CLI tests |
| E02-REQ-18 | Write fails in the second project tree | Persons, organisations and the first tree committed; second tree absent | Integration test |
| E02-REQ-26 | Column added to a mapped class only | Fixture comparison test fails | Test run on a scratch change |

Verify: On a fresh checkout, `uv sync` then `uv run pytest` runs the stub refresh end to end and leaves every stub record in the target tables with its `source_system` and fingerprint.

## References

- parent — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/epic-oscar-reading-and-refresh.md, sections Requirements, Done when, Notes
- architecture — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md, sections Story seam contracts, Component and state flows, AD-19 to AD-23, AD-26, AD-27, Spine impact and deferred
- architecture — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md, sections AD-12, AD-13, AD-16

## Notes

- Decision (2026-12-15): Risk high: every later story and plugin writes through this path, and a wrong canonical form or write order corrupts every target row. Check beyond the criteria: after the stub refresh, recompute the fingerprint from each stored row's values and compare it with the stored `fingerprint`.
- Decision (2026-12-15): Story 2.1 proves creations on an empty target only; a refresh over stored rows is story 2.2's to define and test.
- Decision (2026-12-15): Story 2.1 logs through `structlog`'s default setup; story 2.3 sets the JSON processor chain and `run_id`.
- Decision (2026-12-15): The E01 code amendment lands here: `TargetConnectionSettings` holds `target_database_url`, and `TargetSettings` extends it with `cdb_role`.

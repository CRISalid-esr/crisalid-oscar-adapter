---
title: 'Stub records reach the target tables'
type: feature
ticket: '1'
created: '2026-12-15'
status: built
baseline_revision: 'e0c1797668e778408f73b804caca8fcf4359c3ea'
route: full
route_source: auto
risk: high
review: quick
review_source: pinned
lenses_ran: [quick]
review_loop_iteration: 0
context:
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md
  - _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Traces:** E02-REQ-01, E02-REQ-02, E02-REQ-03, E02-REQ-04, E02-REQ-05, E02-REQ-06, E02-REQ-07, E02-REQ-08, E02-REQ-09, E02-REQ-10, E02-REQ-11, E02-REQ-16, E02-REQ-18, E02-REQ-25, E02-REQ-26, INV-1, INV-2, INV-5, INV-6, INV-8, SC-3

**Problem:** No code reads Oscar or writes the target tables: `coa.oscar`, `coa.plugins`, `coa.sync` and `coa.cli` do not exist.

**Approach:** Build the first end-to-end path: `coa refresh` loads a plugin by entry-point name, runs its `transform` in one read-only Oscar transaction, checks the snapshot, and inserts every record into an empty target in the AD-19 phases. A separate test-only package `coa_stub` proves it against a fixture Oscar schema.

## Boundaries & Constraints

**Always:** INV-1 (every Oscar transaction `REPEATABLE READ READ ONLY`; tests use a `SELECT`-only role). INV-2 (`open_document` opens `rb` only, under the resolved root). INV-5 (no institution convention in `coa`). INV-6 (stub is its own package, loaded by name). INV-8 (duplicate `source_key` per type refused). Follow the seam contracts of the E02 tech design (public names, `TargetSnapshot`, `plan_refresh`/`apply_plan` signatures, settings table, exit codes 0/1/2). AD-22 canonical form exactly. Fingerprint and target row values come from one `canonical_form`.

**Never:** Change schema `coa`, `TARGET_MODEL_VERSION`, migrations `0001`–`0003` or the CDB grants. Drop `cdb_role` from `TargetSettings`. Updates, soft deletes, restorations, delete guard (story 2.2). Run lock, run table, migration `0004`, `run_id`, JSON processor chain (story 2.3). Write to or modify the Oscar database or checkout. Use real Oscar data in fixtures.

## I/O & Edge-Case Matrix

| ID | Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----|----------|--------------|---------------------------|----------------|
| E02-REQ-25, -16, -11, -18 | Stub refresh | `COA_INSTITUTION=stub`, empty target, fixture Oscar rows | Exit 0; one row per stub record, `source_system` = `COA_SOURCE_SYSTEM`, 64-char fingerprint equal to the one recomputed from the stored row | — |
| E02-REQ-11 | Equivalent records | Differ only in `identifiers`/`subjects` order or datetime offset | Same fingerprint, same canonical values | — |
| E02-REQ-02 | Read-only | `oscar_session()` | `transaction_read_only` on, isolation `repeatable read`; `INSERT` rejected | PostgreSQL error |
| E02-REQ-03 | Time zone | Oscar `timestamp` `2026-07-01 12:00` | `2026-07-01 12:00+02:00` (Europe/Paris) | — |
| E02-REQ-04 | Path escape | `../x`, absolute path, or symlink leaving root | Raises; no file opened | Raise |
| E02-REQ-07 | Unknown plugin | `COA_INSTITUTION=nope` | Exit 2, message names `nope`, no Oscar connection | — |
| CLI contract | Missing setting | `COA_SOURCE_SYSTEM` unset | Exit 2 naming it | — |
| CLI contract | No CDB role | `COA_CDB_ROLE` unset | Refresh runs, exit 0 | — |
| E02-REQ-09 | Plugin raises | `RuntimeError("boom")` | Exit 1; class and message logged; schema `coa` empty | Log |
| E02-REQ-10, AD-21 | Invalid snapshot | Duplicate key; dangling `*_key`; parent cycle (project or organisation); cross-tree `funding_key` | `InvalidSnapshotError`; CLI exit 1; schema `coa` empty | — |
| E02-REQ-18 | Write fails | DB error in the 2nd project tree | Persons, organisations, 1st tree committed; 2nd tree absent | Exit 1 |
| E02-REQ-26 | Fixture drift | Column in mapped class only, or in SQL only | Comparison test fails | — |

</frozen-after-approval>

## Code Map

- `src/coa/target/settings.py` -- split: `TargetConnectionSettings` (`target_database_url`, `COA_` prefix, `.env`), `TargetSettings(TargetConnectionSettings)` adds `cdb_role`. `migrations/env.py` keeps `TargetSettings`.
- `src/coa/target/tables.py` -- `TARGET_TABLES` (dependency order) and per-table `Table`s; insert through these. FKs are `DEFERRABLE INITIALLY DEFERRED`, so insert order inside a transaction is free. `created_at`/`updated_at` default `now()` = transaction time (AD-19).
- `src/coa/target/records.py` -- the seven frozen records; `identifiers`/`subjects` are tuples; `FileVersionRecord.uploaded_at` is the only datetime.
- `tests/conftest.py` -- session container `admin_url`, per-test `target_db` (owner `coa_owner`). Extend with an Oscar fixture database fixture; reuse the pattern.
- `pyproject.toml` -- add `typer~=0.29.3`, `structlog~=26.1.0`, `[project.scripts] coa = "coa.cli:app"`, dev dep `coa-stub` with `[tool.uv.sources] coa-stub = { path = "tests/plugins/stub", editable = true }`; refresh `uv.lock`.
- Oscar entities (read-only): `/home/joachim/code/oscar/module/Oscar/src/Oscar/Entity/` (path from `AGENTS.local.md`). Defaults: table = lowercase class, ManyToOne column `<prop>_id`, PK `id integer` with `<table>_id_seq`. `TraitTrackable`: `status integer`, `datecreated`/`dateupdated`/`datedeleted` timestamp. `contractdocument` links activity by `grant_id`, upload time `dateupdoad` (sic), file `path`. `workpackage.activity_id`; `project` has no parent and no status; join tables `activity_discipline`, `project_discipline` have composite PKs.
- `.github/workflows/ci.yml` -- unchanged: `uv sync --locked` installs the stub; `uv run pytest` runs the end-to-end refresh.

## Tasks & Acceptance

**Execution:**
- [x] `src/coa/target/settings.py` -- split settings as in Code Map -- `coa refresh` must not need `COA_CDB_ROLE`.
- [x] `src/coa/oscar/` -- `OscarBase`, 20 mapped classes (Design Notes), `OscarTimestamp`, `OscarSettings`, `oscar_session()`, `open_document()` -- E02-REQ-01..04; imports nothing else from `coa`.
- [x] `tests/fixtures/oscar_schema.sql` -- DDL for exactly the mapped tables and columns, types from the entities -- E02-REQ-26.
- [x] `src/coa/plugins/` -- `TargetSnapshot`, `InstitutionPlugin`, `PluginFactory`, `load_plugin(name)` via `importlib.metadata.entry_points(group="coa.institutions")`, `UnknownPluginError` -- E02-REQ-05, -06.
- [x] `src/coa/sync/` -- `SyncSettings`, `canonical_form`, `fingerprint`, `InvalidSnapshotError`, `TableCounts`, `RefreshCounts`, `RefreshPlan` (`planned`), `plan_refresh`, `apply_plan` -- E02-REQ-10, -11, -16, -18, AD-21, AD-22, AD-19.
- [x] `src/coa/cli.py` -- Typer app `coa`, command `refresh` (Design Notes) -- E02-REQ-06..09, CLI contract.
- [x] `tests/plugins/stub/` -- `pyproject.toml` (uv_build, entry point `stub = "coa_stub:create_plugin"`, no dependencies), `src/coa_stub/__init__.py` reading the fixture tables through `coa.oscar` -- E02-REQ-25.
- [x] `pyproject.toml`, `uv.lock`, `.env.example` -- deps, script, stub source; document the new `COA_` settings with placeholders.
- [x] `tests/` -- unit: canonical form/fingerprint, snapshot checks, `open_document`, `load_plugin`. Integration: Oscar read-only + time zone, fixture-vs-mapping comparison, `apply_plan` phases and 2nd-tree failure. CLI: unknown plugin, missing setting, plugin error, invalid snapshot, `COA_CDB_ROLE` unset, end-to-end stub refresh with fingerprint recomputation.

**Acceptance Criteria:**
- E02-REQ-25: WHEN `uv sync` then `uv run pytest` run on a fresh checkout, the stub refresh shall run end to end and leave every stub record in its target table with `source_system` and fingerprint.
- E02-REQ-11: WHEN a stored row is read back after the stub refresh, the fingerprint recomputed from its values shall equal the stored `fingerprint`.
- E02-REQ-08: The CLI shall open no connection that writes schema `coa` before `transform` returns.
- AD-19: `coa.sync` shall commit project trees in `source_key` order of their root project, each in its own transaction.
- `uv run ruff check .`, `uv run ruff format --check .` and `uv run mypy` shall pass.

## Implementation Notes

- Files: `coa.oscar` = `settings.py`, `types.py` (`OscarTimestamp`, zone `ContextVar`), `model.py` (20 classes, attributes keep Oscar column names), `session.py`, `documents.py` (adds `DocumentPathError` and an optional `settings` argument to `open_document`); `coa.sync` = `settings.py`, `canonical.py`, `refresh.py`; `coa.plugins` in `__init__.py`.
- `oscar_session()` rolls back on exit, which expires loaded ORM objects: a plugin builds its records inside `transform`.
- mypy: `explicit_package_bases` and `mypy_path = "src,.,tests/plugins/stub/src"`, so the stub checks as top-level `coa_stub`.
- Fixture rows live in `tests/fixtures/oscar_rows.sql`; `OscarDatabase.load_rows()` inserts them as the admin.
- CLI logs use structlog's default configuration (the JSON processor chain is story 2.3). A write error logs the PostgreSQL message, whose `DETAIL` can hold the failing row's business values.

## Plan Change Log

## Review Triage Log

**Pass 1 (quick lens):** high 0, medium 2, low 2, false 1, maybe-false 0.

| Finding | Verdict | Route | Evidence / action |
|---|---|---|---|
| `cli.py`: `create_engine` for the target URL outside the `try`; a malformed URL escapes as a traceback | medium | patch | `ArgumentError` is raised before the `try` that catches `SQLAlchemyError`, so no structlog line is written. Moved inside the `try`. |
| `cli.py`/`load_plugin`: a plugin import error or a non-callable factory goes unlogged | medium | patch | Only `UnknownPluginError` is caught, so other load errors surface as a raw traceback. Now logged with `error_class` and `message`, exit 1, with a CLI test. |
| `documents.py`: `open_document()` without settings needs `COA_OSCAR_DATABASE_URL` | low | patch | `OscarSettings()` requires `oscar_database_url`, and E04 calls `open_document(source_path)`. It now reads only the document root. |
| Stub skips the activity without a project and its participation | false | reject | `funding.project_key` is NOT NULL, so such a row cannot be a valid record. The tech design hands this case to the E03 plugin. The test expects the skip, so no wrong outcome happens. |
| Organisation parent cycle tested at unit level only, not through `coa refresh` | low | patch | The matrix row says CLI exit 1. Added an `organisation-cycle` case to the CLI test. |

## Design Notes

**Mapped columns** (only these; E03/E04 add more). Every table: `id` PK; trackable tables also `status`, `datecreated`, `dateupdated`, `datedeleted`. Then: `activity` label, description, oscarnum, codeeotp, datestart, dateend, datesigned, amount, numbers (`str`), project_id, activitytype_id, currency_id. `project` code, acronym, label, description, datecreated, dateupdated. `person` firstname, lastname, email, ladaplogin. `organization` fullname, shortname, code, city, codepays, url, rnsr, siret, parent_id, typeobj_id. `activityperson`/`projectmember` person_id, activity_id|project_id, roleobj_id, main, role, datestart, dateend. `activityorganization`/`projectpartner` organization_id, activity_id|project_id, roleobj_id, main, role, datestart, dateend. `user_role` role_id, principal, parent_id. `organizationrole` label, principal. `organizationtype` label, root_id. `activitytype` label, lft, rgt. `contractdocument` grant_id, typedocument_id, path, filename, filetypemime, filesize, version, dateupdoad, private, location, status. `typedocument` label. `currency` label, symbol. `workpackage` activity_id, code, label, description, datestart, dateend. `workpackageperson` workpackage_id, person_id, duration. `discipline` label, centaureid. Join tables: their two columns. Oscar `date` → `date`; `datetime` → `OscarTimestamp`; `float` → `Double`. Relationships `viewonly=True` where a plugin navigates (activity→project, contractdocument→activity, etc.).

**Time zone:** `oscar_session(settings=None)` sets a module `ContextVar` with `ZoneInfo(COA_OSCAR_TIMEZONE)` for its duration; `OscarTimestamp.process_result_value` attaches it (default `Europe/Paris` outside a session). Session: engine with `isolation_level="REPEATABLE READ"`, `postgresql_readonly=True`; always rolls back, closes and disposes on exit.

**Sync in 2.1:** `plan_refresh` keeps the seam signature; it runs the AD-21 checks and plans every record as a creation. `conn` and `max_delete_ratio` are accepted and unused until story 2.2 (keeps callers stable). `SyncSettings.max_delete_ratio` default `0.2` exists now. Trees: root via `parent_key` chain; funding → its project's tree; participation/organisation_role → `project_key`'s tree; file_version → its funding's tree. Cross-tree check: a row's `funding_key` funding must be in the row's project tree. Row values: `canonical_form(record) | {"source_system", "fingerprint"}`; tuples become lists for JSONB. `fingerprint`: `json.dumps(form, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=…)` with ISO dates and `str(Decimal)`, then SHA-256 of UTF-8.

**CLI order:** read `RefreshSettings`, `SyncSettings`, `OscarSettings`, `TargetConnectionSettings` (any `ValidationError` → exit 2 naming the `COA_` variable) → `load_plugin` (exit 2) → factory once → `transform` in `oscar_session()` (exception → `structlog` error with `error_class` and `message`, exit 1) → `plan_refresh` (`InvalidSnapshotError` → exit 1) → `apply_plan` (`SQLAlchemyError` → exit 1). CLI tests `monkeypatch.chdir(tmp_path)` so a developer `.env` is never read.

**Test databases:** a per-test Oscar fixture database in the session container, loaded from `tests/fixtures/oscar_schema.sql` with synthetic rows inserted by the admin, plus a `SELECT`-only role `oscar_reader` (synthetic password). The read-only `INSERT` test also runs as a role that has `INSERT`, so the refusal is shown to come from `READ ONLY`. Fixture comparison: reflect the loaded database and compare table and column name sets with `OscarBase.metadata`. Stub: one record per fixture row of organization, person, project, activity (as funding), workpackage (as `work_package` child of its activity's project), activityperson, activityorganization, contractdocument; rows include an organisation parent, a `funding_key` on a participation and an `uploaded_at` timestamp.

## Verification

**Commands:**
- `uv sync --locked` -- expected: installs `coa` and `coa_stub`
- `uv run ruff check . && uv run ruff format --check . && uv run mypy` -- expected: clean
- `uv run pytest` -- expected: all pass, including the end-to-end stub refresh
- Scratch check (not committed): add one column to a mapped class only, run the fixture comparison test -- expected: fails; then revert.

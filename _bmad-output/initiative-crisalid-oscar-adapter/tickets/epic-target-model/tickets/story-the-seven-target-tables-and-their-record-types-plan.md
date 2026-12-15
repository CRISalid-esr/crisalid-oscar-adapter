---
title: 'The seven target tables and their record types'
type: feature
ticket: '2'
created: '2026-12-15'
status: built
baseline_revision: 'cbde57f4ea10a5948f74346c37e0492506edc3a1'
route: full
route_source: auto
risk: high
review: quick
review_source: pinned
lenses_ran: [quick]
review_loop_iteration: 0
context:
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Traces:** E01-REQ-04, E01-REQ-05, E01-REQ-06, E01-REQ-07, E01-REQ-08, E01-REQ-09, E01-REQ-10; INV-3, INV-7, INV-8, INV-9; SC-1

**Problem:** Story 1 left schema `coa` holding only an empty `coa_meta`. E02 cannot write and CDB cannot read anything until the seven target tables, their vocabularies, record types and the model version exist.

**Approach:** Add `vocab.py`, `records.py` and `version.py`, extend `tables.py` to the tech design's seven tables, and add migration `0003_target_tables`, which creates them and writes `coa_meta.model_version`. Tests prove the migration and `tables.py` agree.

## Boundaries & Constraints

**Always:**
- INV-7: every target table has `deleted_at`, and every reference is `ON DELETE RESTRICT`.
- INV-8: `unique (source_system, source_key)` on every target table. Records carry `source_key` and no bookkeeping or `source_system` (AD-16).
- INV-9: only migration `0003` changes `coa`, it writes `model_version`, and it has a working `downgrade`. The history stays one linear head (AD-17).
- INV-3: CDB reads the new tables through story 1's default privileges. `0003` adds no grant.
- AD-12 references: composite `(source_system, <x>_key)` foreign keys, `DEFERRABLE INITIALLY DEFERRED`.
- AD-13 dates: calendar days are `date`, instants are `timestamptz`.
- AD-15 vocabularies: one `CHECK` per vocabulary column, listing exactly the `StrEnum` values.
- Columns, types, nullability and defaults exactly as in the tech design's Data schema.

**Never:**
- Description extraction columns (epic-llm-extraction), `coa_internal` tables of other epics, writing rows (E02 `coa.sync`), fingerprint computation (E02).
- Business `CHECK`s on dates or amounts, other than the currency rule.
- Changing migrations `0001` or `0002`, or the CDB grants.

**Decisions:**
- The first `TARGET_MODEL_VERSION` is `0.1.0` (pre-release semver): breaking changes may ship as minor bumps until CDB's first import works against the schema.

## I/O & Edge-Case Matrix

| ID | Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----|----------|--------------|---------------------------|----------------|
| E01-REQ-09 | Fresh upgrade | Empty PG 16 / 18 | `upgrade head` creates the seven tables in `coa`; head is `0003` | No error expected |
| E01-REQ-10 | Version at head | After `upgrade head` | One `coa_meta` row: `model_version = TARGET_MODEL_VERSION` | No error expected |
| E01-REQ-09 | No drift | After `upgrade head` | Alembic autogenerate against `tables.metadata`, limited to `coa` and `coa_internal`, finds no difference | No error expected |
| E01-REQ-06 | Duplicate identity | Second row with the same `(source_system, source_key)` in each table | Refused | Unique violation |
| E01-REQ-06 | Same key, other system | Same `source_key`, different `source_system` | Accepted | No error expected |
| E01-REQ-04 | Dangling reference | Row whose `<x>_key` matches no row, committed | Refused at commit | FK violation |
| E01-REQ-04 | Child before parent | Child inserted before its parent, same transaction | Commit succeeds (deferred FK) | No error expected |
| INV-7 | Delete referenced row | `DELETE` a `project` that a `funding` references | Refused | FK violation |
| E01-REQ-04 | Vocabulary drift | Every vocabulary `CHECK` | Its literals equal its `StrEnum` values; a value outside the enum is refused | Check violation |
| E01-REQ-04 | Currency rule | `funding` with `amount` set, `currency` null | Refused | Check violation |
| INV-3 | CDB reads | CDB role, each of the seven tables | `SELECT` succeeds; `INSERT` refused | Permission denied |
| E01-REQ-08 | Record shape | Record with an extra field, bookkeeping field, wrong vocabulary or naive instant; or an attempt to mutate one | Refused | `ValidationError` |
| INV-9 | Round trip | `upgrade head` → `downgrade 0002` → `upgrade head` | Tables gone and `coa_meta` empty after `0002`; head restored | No error expected |

</frozen-after-approval>

## Code Map

- `src/coa/target/tables.py` -- extend. Keep `COA`, `COA_INTERNAL`, `metadata` and `coa_meta` unchanged; story 1's tests and `env.py` import them.
- `src/coa/target/migrations/env.py` -- add an `include_name` hook limiting reflection to schemas `coa` and `coa_internal` (note from story 1's review). Leave the rest alone.
- `src/coa/target/migrations/versions/0002_coa_meta_and_grant.py` -- precedent: inline `op.create_table` with no import of the live `tables.py` (story 1 review, finding 1). `0003` follows it.
- `tests/conftest.py` -- reuse `TargetDatabase` (`upgrade`, `downgrade`, `owner_engine`, `cdb_engine`, `alembic_config`) and `CDB_ROLE`.
- `tests/integration/test_migrations.py` -- story 1's tests. `test_upgrade_head_creates_schemas_meta_and_version_table` asserts head `"0002"` and an empty `coa_meta`. Update it to `"0003"` and one row.
- Stack: pydantic 2.14 (PEP 695 generic models supported), alembic 1.20 (autogenerate compares types and FKs, but not CHECK constraints or server defaults), SQLAlchemy 2.1.

## Tasks & Acceptance

**Execution:**
- [x] `src/coa/target/vocab.py` -- the nine `StrEnum`s of the tech design, with values exactly as listed -- AD-15.
- [x] `src/coa/target/version.py` -- `TARGET_MODEL_VERSION: Final = "0.1.0"` -- E01-REQ-10.
- [x] `src/coa/target/records.py` -- `_Record` base (`frozen=True, extra="forbid"`, `source_key: str`); `Identifier[T: StrEnum]` and `Subject`; the seven `<Entity>Record`s with tech design fields, required fields per its table, `tuple[...] = ()` for lists, `Decimal` for money and hours, `date` for calendar days, `AwareDatetime` for `uploaded_at` -- E01-REQ-08, AD-16.
- [x] `src/coa/target/tables.py` -- the seven tables: a `_bookkeeping()` column/constraint helper, the `(source_system, updated_at)` index, `_ref()` for a composite deferrable FK plus its index, and `_vocab_check()` building each `CHECK` from its enum -- E01-REQ-04..07.
- [x] `src/coa/target/migrations/versions/0003_target_tables.py` -- create the tables in dependency order with inline definitions and hard-coded vocabulary literals; insert the `coa_meta` row (`ON CONFLICT (id) DO UPDATE`) with the version literal and `now()`. The downgrade drops the tables in reverse order and deletes the row -- E01-REQ-09, E01-REQ-10, AD-17.
- [x] `src/coa/target/migrations/env.py` -- `include_name` filter on schemas -- needed for the no-drift test.
- [x] `tests/integration/test_migrations.py` -- update the head assertion to `0003` with one `coa_meta` row.
- [x] `tests/integration/test_target_tables.py` -- matrix rows: no drift, version, duplicates and FKs per table (minimal valid row builders), vocabulary `CHECK` literals parsed from `pg_get_constraintdef`, currency rule, CDB select and insert on each table, round trip.
- [x] `tests/unit/test_records.py` -- the record shape matrix row, plus a valid instance of each record.

**Acceptance Criteria:**
- E01-REQ-05: each of the seven tables shall carry `id`, `source_system`, `source_key`, `created_at`, `updated_at`, `deleted_at` and `fingerprint` with the tech design's types and defaults.
- E01-REQ-07: date columns shall be `date`, and `uploaded_at` and the bookkeeping times shall be `timestamptz`.
- E01-REQ-08: `coa.target.records` shall export exactly one `<Entity>Record` per target table.
- SC-1: when CI runs, ruff, `mypy --strict` and pytest shall pass on PostgreSQL 16 and 18.

## Implementation Notes

- `tests/integration/test_migrations.py`: besides the head assertion, two other story 1 assertions expected an empty `coa_meta` (`test_cdb_can_select_coa_meta`, the re-upgrade in the round trip); both now expect one row.
- `tables.py` also exports `TARGET_TABLES` (the seven tables in dependency order), used by the tests.
- Records have no length validator on `currency` or `country_code`; the database types (`char(3)`, `char(2)`) refuse longer values.
- The no-drift test runs `alembic check` through `env.py`. Checked by hand that it fails on a changed column type, nullability, index columns and FK deferral.

## Plan Change Log

## Review Triage Log

**Pass 1 (quick lens):** high 0, medium 0, low 4, false 0, maybe-false 0.

| # | Finding | Verdict | Route | Evidence / action |
|---|---------|---------|-------|-------------------|
| 1 | Records accept `Decimal` scale and `int` ranges the columns round or overflow; `char(n)` pads short values | low | reject | Rounding is real (`1.005` → `1.01`), but the fingerprint comes from the record, so change detection stays stable. Overflow needs amounts above 10^16. Bounding the record fields would fail a refresh on dirty source values, against the "required fields follow the source" rule. Quantising money is the plugin's mapping job (E03). |
| 2 | `pydantic` imported directly but not declared | low | patch | Only transitive through `pydantic-settings`; the spine's stack pins Pydantic 2.14.4. Patched: `pydantic~=2.14.4` in `pyproject.toml`, relocked. |
| 3 | Column types checked against `tables.py`, not against the tech design | low | reject | `tables.py` and `0003` checked against the Data schema by inspection during step 3. A second hand-written copy of the schema in tests adds a third source to keep in step. |
| 4 | Required-field test misses five required fields | low | patch | `participation.project_key`/`person_key`, `organisation_role.project_key`/`role`, `file_version.funding_key` missing from the parametrization. Patched: added. |

## Design Notes

- **`0003` is frozen.** It inlines its columns and vocabulary literals instead of importing `tables.py` or `vocab.py`, so a later vocabulary change cannot rewrite history. Drift between the head schema and the live code is caught by the autogenerate test (columns, types, FKs, indexes) and by the `CHECK`-literal test, which autogenerate cannot compare.
- **The version literal lives in `0003`.** A later migration that changes `coa` writes its own literal (AD-17). The test compares the head row with `TARGET_MODEL_VERSION`.
- **Constraint names:** `<table>_source_uq`, `<table>_<col>_fk`, `<table>_<col>_check`, `ix_<table>_source_updated`, `ix_<table>_<col>`. They are explicit, so autogenerate and the migration agree.
- **Typed identifiers**, one generic for the three vocabularies:
  ```python
  class Identifier[T: StrEnum](BaseModel):
      model_config = ConfigDict(frozen=True, extra="forbid")
      type: T
      value: str
  class PersonRecord(_Record):
      given_name: str | None = None
      identifiers: tuple[Identifier[PersonIdentifierType], ...] = ()
  ```
- **No currency validator on the record.** The database `CHECK` enforces the currency rule, so the rule lives in one place.

## Verification

**Commands:**
- `uv run ruff check . && uv run ruff format --check .` -- expected: clean.
- `uv run mypy` -- expected: no errors.
- `uv run pytest` and `COA_TEST_POSTGRES_IMAGE=postgres:16 uv run pytest` -- expected: all green on both.


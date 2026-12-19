---
title: 'Model 0.3.0 renames structure roles and adds the requester role'
type: feature
ticket: '1'
created: '2026-12-19'
status: built
baseline_revision: 'add559079047986efcea54f1d1120116e065678c'
route: full
route_source: auto
risk: medium
review: quick
review_source: pinned
lenses_ran: [quick]
review_loop_iteration: 0
context:
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-acceptance-fixes/epic-acceptance-fixes.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-acceptance-fixes/arch-epic-acceptance-fixes/arch-epic-acceptance-fixes.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/paris1-mapping.md
  - src/coa/target/vocab.py
  - src/coa/target/version.py
  - src/coa/target/migrations/versions/0003_target_tables.py
  - src/coa/target/migrations/versions/0005_project_extraction.py
  - institutions/paris1/src/coa_paris1/mapping.py
  - tests/integration/test_target_tables.py
  - tests/integration/test_run_table.py
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Traces:** E05-REQ-01, E05-REQ-02, E05-REQ-03, E05-REQ-04, E05-REQ-05, INV-5, INV-7, INV-9

**Problem:** The acceptance test found that organisation roles pointing at laboratories or departments are named `*_institution` (P3), and the model has no participation role to link a principal investigator to a funding (P2.1).

**Approach:** Migration `0006` renames the two structure roles in the role `CHECK` and in existing rows, adds `requester` to the participation `CHECK`, and writes model version `0.3.0`; the Python vocabularies, `TARGET_MODEL_VERSION` and the Paris 1 mapping change with it.

## Boundaries & Constraints

**Always:** INV-5 (common code stays generic), INV-7 (soft-deleted rows are renamed, never removed by the upgrade), INV-9 (version `0.3.0` in `version.py` and `coa_meta`). Python vocabularies and `CHECK` constraints agree at head (AD-15). Migration `0006` uses inline literals and its own frozen `_set_model_version` (like `0005`). Upgrade order (AD-51): drop org role check, rename rows (live and soft-deleted, `updated_at = now()`), recreate check, replace participation check, set version. The rename leaves `fingerprint`, `source_role_label`, `deleted_at` untouched; other roles' rows are untouched, `updated_at` included. Test rows are synthetic (INV-4).

**Never:** change tables, columns, keys or fingerprint code; touch `coa_stub`; change how `coa_paris1` builds participations, requester participations, activity-only links or funding keys (story 5.2); edit `docs/coa-target-model.md` (story 5.2, it stays untracked); import Python vocabularies or fingerprint code into the migration.

## I/O & Edge-Case Matrix

| ID | Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----|----------|--------------|---------------------------|----------------|
| E05-REQ-01, -03, AD-15 | Head schema | Database at head | Each role `CHECK` lists exactly its `StrEnum` values; `host_structure` org role and `requester` participation insert | Inserting `host_institution` or `managing_institution` raises `IntegrityError` on `organisation_role_role_check` |
| E05-REQ-02, AD-51 | Upgrade with old rows | At `0005`: live and soft-deleted `host_institution` and `managing_institution` rows plus a `funder` row, all with an old `updated_at` | No old name remains; renamed rows have a later `updated_at`, same `fingerprint`, `source_role_label`, `deleted_at`; `funder` row unchanged | No error expected |
| E05-REQ-04, INV-9 | Version | Upgrade to head | `coa_meta.model_version` = `TARGET_MODEL_VERSION` = `0.3.0`; Alembic head `0006` | No error expected |
| AD-51 | Downgrade | At head: one `requester` participation, one `host_structure` row; downgrade to `0005` | `requester` row deleted; role reads `host_institution` with a later `updated_at`; version `0.2.0` | No error expected |
| E05-REQ-05 | Paris 1 roles | Fixture links with "Composante responsable", "Composante de gestion", "Tutelle gestionnaire" | Roles `host_structure`, `managing_structure`, `managing_structure`, Oscar label in `source_role_label` | No error expected |

</frozen-after-approval>

## Code Map

- `src/coa/target/vocab.py` -- `ParticipationRole` gains `REQUESTER`; `OrganisationRoleType` `HOST_INSTITUTION`/`MANAGING_INSTITUTION` become `HOST_STRUCTURE`/`MANAGING_STRUCTURE`. Module docstring still says rename = major bump; rewrite to AD-52 (below 1.0.0 any breaking or additive vocabulary change is a minor bump).
- `src/coa/target/version.py` -- `TARGET_MODEL_VERSION` `"0.2.0"` → `"0.3.0"`.
- `src/coa/target/tables.py` -- no edit; `_vocab_check` builds the checks from the enums, so autogenerate stays clean.
- `src/coa/target/migrations/versions/0003_target_tables.py:174-197` -- the two check names and literal lists to mirror; do not edit.
- `src/coa/target/migrations/versions/0005_project_extraction.py` -- pattern for header docstring, `_set_model_version`, `MODEL_VERSION`/`PREVIOUS_MODEL_VERSION`.
- `institutions/paris1/src/coa_paris1/mapping.py:114-116` -- `ORGANISATION_ROLES` three entries.
- `tests/integration/test_target_tables.py` -- `:121` head `"0005"`; `:394-400` `test_round_trip_through_0004` asserts `"0.2.0"`. `VOCABULARY_COLUMNS` check test already covers AD-15.
- `tests/integration/test_migrations.py:51` -- head `"0005"`.
- `tests/integration/test_run_table.py:97` -- `0.1.0` stays correct after the walk down; its comment names `0005` only.
- `tests/conftest.py` -- `TargetDatabase.upgrade(revision)`, `.downgrade(revision)`, `.owner_engine()`.
- `tests/institutions/paris1/paris1_rows.sql` -- `organizationrole` ids 1-3 (`:86`), `activityorganization` ids 1-7 (`:152`), header comment `:17`. Org 12 (lab) is already in the closure.
- `tests/institutions/paris1/test_mapping.py:416-431` -- `test_organisation_roles` expects keys 1 and 2 and `managing_institution`; `:505` loops over roles.
- `tests/institutions/paris1/test_refresh.py:127,158` -- `organisation_role` count 2 and `{"created": 2}`.

## Tasks & Acceptance

**Execution:**
- [x] `src/coa/target/vocab.py`, `src/coa/target/version.py` -- rename members, add `REQUESTER`, docstring per AD-52, version `0.3.0` -- contract change.
- [x] `src/coa/target/migrations/versions/0006_structure_roles_and_requester.py` -- new revision `0006` (down `0005`) with upgrade and downgrade in the AD-51 order, inline role tuples for 0.2.0 and 0.3.0 -- the schema and data change.
- [x] `tests/integration/test_structure_roles_migration.py` -- new: upgrade-with-old-rows and downgrade rows of the matrix, plus refusal of `host_institution`/`managing_institution` at head and acceptance of `requester` and `host_structure` -- migration proof.
- [x] `tests/integration/test_target_tables.py`, `tests/integration/test_migrations.py`, `tests/integration/test_run_table.py` -- head `0006`, version `0.3.0` at head and `0.1.0` after downgrade to `0004`, comment fix -- keep the history walk consistent.
- [x] `institutions/paris1/src/coa_paris1/mapping.py` -- three labels to the new members -- E05-REQ-05.
- [x] `tests/institutions/paris1/paris1_rows.sql`, `test_mapping.py`, `test_refresh.py` -- add `organizationrole` 4 "Composante responsable" and 5 "Tutelle gestionnaire", `activityorganization` 8 and 9 linking lab 12 to activity 2 with them; update header comment, the role assertions (four roles, three structure ones with label) and refresh counts -- plugin proof.

**Acceptance Criteria:**
- INV-5: WHEN CI runs, ruff check, ruff format check, `mypy --strict`, pytest and the Paris 1 plugin job shall pass.
- E05-REQ-01: WHEN the source tree is searched, `host_institution` and `managing_institution` shall appear only in migrations `0003` and `0006` and their tests.

## Implementation Notes

## Plan Change Log

## Review Triage Log

Pass 1 (quick): 0 findings (high 0, medium 0, low 0, false 0, maybe-false 0). The reviewer checked the AD-51 upgrade and downgrade order, the untouched columns, inline literals, CHECK order against the StrEnums, the version, where the old names remain, the Paris 1 fixtures and the matrix coverage. Lint, mypy and the full pytest run (498 passed) were run on the main side.

## Design Notes

The new migration test seeds rows at `0005` with raw SQL and an explicit old `updated_at` (e.g. `'2020-01-01'`) so "later" is a strict comparison, not a race with `now()`. Seed in a committed transaction before `upgrade("0006")`. Parent rows (project, organisation, person) are needed for the foreign keys; mirror `MINIMAL_ROWS` in `test_target_tables.py` rather than importing it, so the migration test does not follow later changes to that helper.

Migration helper shape:

```python
def _replace_check(name: str, table: str, column: str, values: tuple[str, ...]) -> None:
    op.drop_constraint(name, table, schema=SCHEMA, type_="check")
    literals = ", ".join(f"'{v}'" for v in values)
    op.create_check_constraint(name, table, f"{column} IN ({literals})", schema=SCHEMA)
```

The organisation role rename must sit between drop and create, so drop and create are called separately there rather than through one helper.

## Verification

**Commands:**
- `uv run pytest tests/integration tests/institutions/paris1` -- expected: all pass.
- `uv run ruff check . && uv run ruff format --check . && uv run mypy` -- expected: clean.
- `uv run pytest` -- expected: all pass.
- `grep -rn "host_institution\|managing_institution" src institutions tests` -- expected: only migration `0003`, `0006` and the new migration test.

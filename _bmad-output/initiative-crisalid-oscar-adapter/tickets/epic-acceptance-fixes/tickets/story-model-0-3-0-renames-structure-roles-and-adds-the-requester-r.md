---
id: 1
type: story
title: "Model 0.3.0 renames structure roles and adds the requester role"
parent: epic-acceptance-fixes
covers: [E05-REQ-01, E05-REQ-02, E05-REQ-03, E05-REQ-04, E05-REQ-05]
invariants: [INV-5, INV-7, INV-9]
context: [_bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-acceptance-fixes/epic-acceptance-fixes.md, _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-acceptance-fixes/arch-epic-acceptance-fixes/arch-epic-acceptance-fixes.md, _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md, _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/paris1-mapping.md, src/coa/target/vocab.py, src/coa/target/version.py, src/coa/target/migrations/versions/0003_target_tables.py, src/coa/target/migrations/versions/0005_project_extraction.py, institutions/paris1/src/coa_paris1/mapping.py, tests/integration/test_target_tables.py, tests/integration/test_run_table.py]
after: [epic-paris1-plugin]
refined: true
hitl: false
risk: medium
---

# Model 0.3.0 renames structure roles and adds the requester role

## Description

Migration `0006` moves the target model to 0.3.0: the two structure roles get their new names in the vocabulary, the check constraint and existing rows, and the participation vocabulary gains `requester`. `coa_paris1` writes the new structure role names; story 5.2 then builds on the `requester` role without touching the schema.

## Requirements

- **E05-REQ-01 — Structure roles:** The `coa` organisation role vocabulary shall hold `host_structure` and `managing_structure`, and no `host_institution` or `managing_institution`.
- **E05-REQ-01 — Old names refused:** IF a writer inserts an organisation role row with role `host_institution` or `managing_institution`, THEN PostgreSQL shall refuse the row.
- **E05-REQ-03 — Requester role:** The `coa` participation role vocabulary shall hold `requester`.
- **AD-15 — Python and CHECK agree:** At head, each role `CHECK` constraint shall accept exactly the values of its Python vocabulary.
- **E05-REQ-02 — Live rows renamed:** WHEN migration `0006` upgrades, the migration shall rename each live `host_institution` row to `host_structure`.
- **E05-REQ-02 — Managing rows renamed:** WHEN migration `0006` upgrades, the migration shall rename each live `managing_institution` row to `managing_structure`.
- **E05-REQ-02 — Soft-deleted rows renamed:** WHEN migration `0006` upgrades, the migration shall rename soft-deleted rows the same way and leave their `deleted_at` unchanged.
- **E05-REQ-02 — Updated time moved:** WHEN migration `0006` renames a row, the migration shall set that row's `updated_at` to the migration time.
- **AD-51 — Other columns kept:** Migration `0006` shall leave `fingerprint` and `source_role_label` unchanged on every renamed row.
- **AD-51 — Other rows kept:** Migration `0006` shall leave every organisation role row with another role unchanged, `updated_at` included.
- **E05-REQ-04 — Model version:** Migration `0006` shall set `coa_meta.model_version` to `0.3.0`.
- **E05-REQ-04 — Code version:** `TARGET_MODEL_VERSION` shall read `0.3.0`.
- **AD-51 — Downgrade drops requesters:** WHEN migration `0006` downgrades, the migration shall delete every `requester` participation row.
- **AD-51 — Downgrade restores names:** WHEN migration `0006` downgrades, the migration shall rename `host_structure` and `managing_structure` rows back and move their `updated_at`.
- **AD-51 — Downgrade restores version:** WHEN migration `0006` downgrades, the migration shall set `coa_meta.model_version` to `0.2.0`.
- **E05-REQ-05 — Responsible structure:** `coa_paris1` shall map the Oscar role "Composante responsable" to `host_structure`.
- **E05-REQ-05 — Managing structure:** `coa_paris1` shall map the Oscar role "Composante de gestion" to `managing_structure`.
- **E05-REQ-05 — Managing tutelle:** `coa_paris1` shall map the Oscar role "Tutelle gestionnaire" to `managing_structure`.

## Invariants & Boundaries

- Binding invariants: `INV-5` (generic common code), `INV-7` (soft deletes), `INV-9` (versioned contract)
- Must not change: tables, columns, keys and fingerprint code; `0006` changes two `CHECK` constraints and renames rows only.
- Must not change: `coa_stub`; it uses neither old role name (AD-50).
- Must not change: how `coa_paris1` builds participations; activity-only links, requester participations and funding keys are story 5.2.
- Expected side effect: the first `coa refresh` after the upgrade rewrites each renamed live row once, for its stale fingerprint (AD-51).
- Out of this story: `docs/coa-target-model.md` (story 5.2).

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E05-REQ-01, -03, AD-15 | Database at head | Each role `CHECK` lists its `StrEnum` values; inserting `host_institution` fails; inserting `requester` participation and `host_structure` role succeeds | Integration test |
| E05-REQ-02, AD-51 | At `0005`, synthetic `host_institution` and `managing_institution` rows, live and soft-deleted, plus one `funder` row; upgrade to `0006` | No old name remains; renamed rows have a later `updated_at`, the same `fingerprint`, `source_role_label` and `deleted_at`; the `funder` row is unchanged | Migration test |
| E05-REQ-04 | Upgrade to head | `coa_meta.model_version` = `TARGET_MODEL_VERSION` = `0.3.0` | Integration test |
| AD-51 downgrade | At head, one `requester` participation and one `host_structure` row; downgrade to `0005` | `requester` row gone; role reads `host_institution` with a later `updated_at`; version `0.2.0` | Migration test |
| Migration history | Walk down to `0003` and back to head | Version assertions hold at each step; autogenerate finds no drift | Existing migration tests, updated |
| E05-REQ-05 | Paris 1 Oscar fixtures with the three structure labels | Organisation roles read `host_structure`, `managing_structure`, `managing_structure` with the Oscar label in `source_role_label` | Plugin test |
| INV-5 | Whole suite | Lint, `mypy --strict`, tests, stub and Paris 1 plugins green | CI |

Verify: `uv run pytest` upgrades a `0005` database holding old-name rows, live and soft-deleted, and shows them renamed with version `0.3.0`, while the Paris 1 fixture refresh writes `host_structure` and `managing_structure`.

## References

- parent — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-acceptance-fixes/epic-acceptance-fixes.md, sections Requirements, Done when
- architecture — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-acceptance-fixes/arch-epic-acceptance-fixes/arch-epic-acceptance-fixes.md, sections Story seam contracts (Vocabularies at 0.3.0, Paris 1 organisation roles), Data schema and migrations, AD-51, AD-52
- architecture — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md, sections Story seam contracts, AD-15, AD-17
- companion — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/paris1-mapping.md, section Organisation roles

## Notes

- Decision (2026-12-19): Risk medium. A wrong rename leaves CDB with role names it does not know; a failing migration is caught by CI and rolls back in its transaction.
- Decision (2026-12-19): This story updates the vocabulary module's docstring, which still says a rename needs a major bump, to AD-52.

---
title: "Acceptance fixes — Epic Technical Design"
template: arch-epic
label: "Epic Technical Design"
version: 1.1.0
status: final
created: "2026-12-18"
updated: "2026-12-19"
view: offer
sources:
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-acceptance-fixes/epic-acceptance-fixes.md
  - docs/initiative-1-acceptance.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/arch-epic-paris1-plugin/arch-epic-paris1-plugin.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/paris1-mapping.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md
  - "Live code: src/coa/target (vocab.py, records.py, tables.py, version.py, migrations 0003 and 0005), src/coa/sync (refresh.py, settings.py), institutions/paris1/src/coa_paris1/plugin.py"
---

# Acceptance fixes — Epic Technical Design

## Table of Contents

- [Context and inherited spine](#context-and-inherited-spine): epic, OKR, invariants, the E01 and E03 decisions this epic amends
- [Codebase grounding](#codebase-grounding): vocabularies, role checks, participation builder, fingerprint and delete guard
- [Story seam contracts](#story-seam-contracts): vocabularies at 0.3.0, requester participation, participation sources, keys
- [Data schema and migrations](#data-schema-and-migrations): migration `0006`, row rename, stale fingerprints, downgrade
- [Component and state flows](#component-and-state-flows): new participation pipeline, first refresh after the change
- [AI and probabilistic boundaries](#ai-and-probabilistic-boundaries): none
- [Invariants and decisions](#invariants-and-decisions): AD-49 to AD-53
- [Stack](#stack): no new dependency
- [Spine impact and deferred](#spine-impact-and-deferred): amendments to E01, E03, the mapping companion and the epic Notes
- [Open questions](#open-questions)

## Context and inherited spine

- **Epic:** [Initiative acceptance findings fixed](../epic-acceptance-fixes.md), requirements E05-REQ-01 to E05-REQ-12. Findings P1, P2 and P3 come from the [acceptance note](../../../../../docs/initiative-1-acceptance.md).
- **Parent:** [initiative](../../../initiative-crisalid-oscar-adapter.md), capability E05.
- **Spine:** [architecture spine](../../../../arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md).
- **Amended siblings:** [E01 tech design](../../epic-target-model/arch-epic-target-model/arch-epic-target-model.md) (AD-15, vocabularies, participation table) and [E03 tech design](../../epic-paris1-plugin/arch-epic-paris1-plugin/arch-epic-paris1-plugin.md) (AD-30, AD-31, keys, record rules). Mapping tables: [paris1-mapping.md](../../epic-paris1-plugin/paris1-mapping.md).
- **OKR:** first institution in the graph (SC-1). Passable: Paris 1 in-scope projects visible through CDB, with the three findings fixed. Binary; no numeric bound.
- **Invariants:** code, not data (INV-4), generic common code (INV-5), soft deletes (INV-7), stable identity (INV-8), versioned contract (INV-9).

**Binding decisions:**

| Decision | What it fixes here |
|---|---|
| Closed vocabularies mirrored by CHECK (AD-15) | `vocab.py` and the two role `CHECK` constraints change together. AD-52 settles the version bump |
| One Alembic history (AD-17) | Migration `0006` follows `0005` and writes `0.3.0` |
| Change detection by fingerprint (spine AD-3, E02 AD-22) | Renamed rows keep their old fingerprint until the next refresh (AD-51) |
| Snapshot checked before write (E02 AD-21) | The delete guard sees the participations that lose their source (AD-53) |
| Derived keys (E03 AD-30) | Extended with the requester key (AD-49) |
| Participations merge per project, person and role (E03 AD-31) | Amended: activity links only, funding key on requesters only (AD-50) |
| Dirty Oscar rows leave scope (E03 AD-37) | Applies to the links that make requesters |

## Codebase grounding

- `coa.target.vocab`: `ParticipationRole` holds `principal_investigator`, `project_member`, `project_manager`. `OrganisationRoleType` holds `HOST_INSTITUTION` and `MANAGING_INSTITUTION`.
- Migration `0003` names the role checks `participation_role_check` and `organisation_role_role_check`. Migration `0005` is the head. It writes `0.2.0` with a frozen `_set_model_version` helper and inline literals.
- `coa_paris1/plugin.py`:
  - `_person_links` reads live `activityperson` links with a mapped role.
  - `_merged_participations` adds `projectmember` links, then groups by project, person and role.
  - `_work_package_participations` sets `funding_key` to the activity.
  - `ROLE_PRIORITY` picks a work package participation's role.
- `coa.sync.refresh`:
  - A row is updated when its stored fingerprint differs from the snapshot's.
  - A soft-deleted row in the snapshot is restored.
  - `_check_cross_tree` checks that a row's funding is in its project tree.
- Delete guard: `COA_MAX_DELETE_RATIO`, default `0.2`, per table. `coa refresh` fails before phase 1 when one table's deletions over live rows exceed it.
- Tests: `tests/integration/test_target_tables.py` compares each `CHECK` with its `StrEnum` and checks `model_version` against `TARGET_MODEL_VERSION`. `tests/integration/test_run_table.py` walks the migration history down and up. `tests/snapshots.py` builds sync fixtures with `funding_key` on non-requester participations. These are sync fixtures, not plugin output, so AD-50 does not bind them.

## Story seam contracts

**Vocabularies at 0.3.0** (story 5.1; Python and `CHECK` in the same change):

| Enum | Values |
|---|---|
| `ParticipationRole` | `principal_investigator`, `project_member`, `project_manager`, `requester` |
| `OrganisationRoleType` | `funder`, `co_funder`, `coordinator`, `beneficiary`, `associated_partner`, `affiliated_entity`, `subcontractor`, `host_structure`, `managing_structure` |

Enum member names follow the values: `REQUESTER`, `HOST_STRUCTURE`, `MANAGING_STRUCTURE`. `TARGET_MODEL_VERSION` is `"0.3.0"`.

**Paris 1 organisation roles** (story 5.1, E05-REQ-05):

| `organizationrole.label` | `OrganisationRoleType` |
|---|---|
| Composante responsable | `host_structure` |
| Composante de gestion | `managing_structure` |
| Tutelle gestionnaire | `managing_structure` |

**Requester participation** (story 5.2, AD-49). One record per in-scope activity and per person with at least one live `principal_investigator` link on that activity:

| Field | Value |
|---|---|
| `source_key` | `oscar:participation:<project.id>:<person.id>:requester:<activity.id>` |
| `project_key` | `oscar:project:<activity.project_id>` |
| `funding_key` | `oscar:activity:<activity.id>` |
| `person_key` | `oscar:person:<person.id>` |
| `role` | `requester` |
| `source_role_label` | `user_role.role_id` of the link (`Responsable scientifique`) |
| `start_date`, `end_date` | null |
| `planned_hours` | null |

**Participation sources** (story 5.2, AD-50):

| Participation | Built from | `funding_key` | Dates |
|---|---|---|---|
| Project-level (merged) | Live mapped `activityperson` links of in-scope activities | null | Earliest start, latest end of the merged links; a null wins (unchanged) |
| Requester | Live `principal_investigator` `activityperson` links of in-scope activities | the activity | null |
| Work package | Live `workpackageperson` rows, role from the activity links (unchanged) | null | null (unchanged) |

`coa_paris1` reads no `projectmember` row. The `ProjectMember` model stays in `coa.oscar`; E05 does not shrink the read model.

**Keys:** unchanged for every other record. A project-level participation that was built only from `projectmember` links leaves the snapshot. `coa refresh` soft-deletes it (INV-7).

## Data schema and migrations

No table or column changes. Migration `0006_structure_roles_and_requester` (story 5.1) changes two `CHECK` constraints and renames rows. The migration uses inline literals, like `0005`.

**Upgrade, in this order:**

1. Drop `organisation_role_role_check`.
2. Rename the roles in `coa.organisation_role`:
   - `UPDATE coa.organisation_role SET role = 'host_structure', updated_at = now() WHERE role = 'host_institution'`;
   - the same statement for `managing_institution` to `managing_structure`.
   - The statements include soft-deleted rows.
3. Create `organisation_role_role_check` with the 0.3.0 list.
4. Drop `participation_role_check`, then create it with `requester` added.
5. Set `coa_meta.model_version` to `0.3.0`, `migrated_at` to `now()`.

The migration leaves `fingerprint`, `source_role_label` and `deleted_at` unchanged.

**Stale fingerprints after the rename.** The fingerprint covers `role`, and only Python computes it. So the next `coa refresh` finds a fingerprint mismatch on each renamed live row and rewrites it. The values are the same, and `updated_at` moves a second time. CDB reads those rows twice; the second read changes nothing. Soft-deleted renamed rows stay as they are until Oscar brings them back.

**Downgrade, in this order:**

1. Delete the `requester` rows of `coa.participation`. A downgrade is a schema rollback, not a refresh. The E01 rollback rule applies: a full refresh rebuilds target data.
2. Recreate `participation_role_check` without `requester`.
3. Drop `organisation_role_role_check`, rename the roles back with `updated_at = now()`, then recreate the check with the 0.2.0 list.
4. Set `model_version` to `0.2.0`.

**Tests that hold the change:**

- At head, each role `CHECK` lists the `StrEnum` values (existing test).
- A test with `host_institution` and `managing_institution` rows at `0005`, live and soft-deleted, runs `upgrade 0006`. Then no row holds an old name and each renamed row's `updated_at` moved.
- `downgrade 0005` restores the old names and removes `requester` rows. `test_run_table.py` keeps its version assertions consistent with the new step.

## Component and state flows

```mermaid
flowchart TD
  B[In-scope activities] --> AL[Live activityperson links with a mapped role]
  AL --> PA[Project-level participations: merge per project, person, role; no funding_key]
  AL -->|principal_investigator links| RQ[Requester participations: one per activity and person; funding_key = activity; no dates]
  AL -->|role per activity and person| WP[Work package participations; no funding_key]
  B --> OR[Organisation roles: host_structure, managing_structure]
  PA --> CL[Closure: referenced persons and organisations]
  RQ --> CL
  WP --> CL
  OR --> CL
  CL --> S[TargetSnapshot]
```

**First refresh after the stories ship, on an existing intermediate database:**

| Table | Effect | CDB sees |
|---|---|---|
| `organisation_role` | Renamed rows rewritten once more for the stale fingerprint | Same values, a new `updated_at` |
| `participation` | Requester rows created | New rows |
| `participation` | Work package rows updated, `funding_key` set to null | Changed rows |
| `participation` | Merged rows updated when `projectmember` dates had widened them | Changed dates |
| `participation` | Rows only `projectmember` gave are soft-deleted | `deleted_at` set |

**Failure path, the delete guard (AD-53):** IF the soft-deleted participations exceed `COA_MAX_DELETE_RATIO` of live participations, THEN `coa refresh` fails before phase 1, writes nothing, and logs the ratio.

## AI and probabilistic boundaries

None. E05 does not touch E04 extraction.

## Invariants and decisions

Local IDs continue above E04's AD-48.

### AD-49 — Each principal investigator requests the activity's funding
- **Binds:** E05
- **Prevents:** a second principal investigator missing from the funding (P2.2); a person-to-funding link that depends on project-level data.
- **Rule:** `coa_paris1` returns one `requester` participation per in-scope activity and per person with a live `principal_investigator` link on that activity.
- **Rule:** The requester key is `oscar:participation:<project.id>:<person.id>:requester:<activity.id>`.
- **Rule:** A requester participation sets `funding_key` to the activity's funding and `project_key` to the activity's project.
- **Rule:** A requester participation has no start date, no end date and no planned hours.
- **Rule:** Several live principal investigator links of one person on one activity give one requester participation.
- **Rule:** The person keeps the project-level `principal_investigator` participation beside the requester participations (E05-REQ-08).
- **Why:** The key has six segments, so it cannot collide with the five-segment project-level key (INV-8). Dates belong to the project-level participation; the user decided the requester link carries none.

### AD-50 — Participations come from activity links; only requesters name a funding
- **Binds:** E05
- **Amends:** E03 AD-31 rule 2 (merge of `projectmember` links) and rule 3 (merged participation has no `funding_key`), and the work package `funding_key` record rule.
- **Prevents:** project-level Oscar roles that no activity confirms; two different meanings of `participation.funding_key`.
- **Rule:** `coa_paris1` builds every participation from live mapped `activityperson` links of in-scope activities.
- **Rule:** `coa_paris1` reads no `projectmember` row.
- **Rule:** `coa_paris1` sets `funding_key` on `requester` participations only.
- **Rule:** A work package participation keeps the role rule of E03 AD-31 and has no `funding_key`.
- **Rule:** The target model allows a person-to-funding link only through a `requester` participation. Each institution plugin keeps that rule; the database does not enforce the rule.
- **Rule:** The test plugin `coa_stub` keeps its funding keys on participations. The keys exercise the sync cross-tree check, and `coa_stub` ships to no institution.
- **Why:** A `CHECK` on `funding_key` would fail migration `0006` on the work package rows that still carry a funding key before the next refresh.

### AD-51 — Migration `0006` renames rows in place and leaves fingerprints to the next refresh
- **Binds:** E05
- **Prevents:** a migration that fails on the new `CHECK`; CDB never seeing the rename; a migration that imports the Python fingerprint code.
- **Rule:** Migration `0006` drops the organisation role check, renames the rows, then creates the 0.3.0 check.
- **Rule:** The rename sets `updated_at` to `now()` on each renamed row, soft-deleted rows included.
- **Rule:** The rename leaves `fingerprint` unchanged. The next `coa refresh` rewrites each renamed live row once.
- **Rule:** The downgrade deletes `requester` participation rows before it recreates the 0.2.0 participation check.

### AD-52 — Before 1.0, a breaking vocabulary change bumps the minor version
- **Binds:** E01, E05, later epics
- **Amends:** E01 AD-15 rule 2.
- **Prevents:** a jump to 1.0.0 for a role rename; AD-15 and the 0.3.0 decision disagreeing.
- **Rule:** WHILE `TARGET_MODEL_VERSION` is below `1.0.0`, a migration that renames or removes a vocabulary value bumps the minor version.
- **Rule:** WHILE `TARGET_MODEL_VERSION` is below `1.0.0`, a migration that adds a value or a column bumps the minor version.
- **Rule:** From `1.0.0`, AD-15 applies unchanged.
- **Why:** Semver gives no compatibility promise below 1.0.0.

### AD-53 — The first refresh after E05 may need a raised delete guard, for one run
- **Binds:** E05, Paris 1 operators
- **Prevents:** a scheduled refresh that fails every time once AD-50 removes `projectmember` participations; a delete guard raised for good.
- **Rule:** IF the first refresh after story 5.2 fails on the `participation` delete guard, THEN the operator reads the logged ratio.
- **Rule:** The operator checks that the deleted keys are project-level participations of projects still in scope.
- **Rule:** The operator then runs `coa refresh` once with a raised `COA_MAX_DELETE_RATIO` and restores the setting after the run.
- **Why:** The common code stays unchanged (INV-5). The delete guard stays the safety net for every later run.

**Invariant check:**

- **INV-4:** holds. Test rows are synthetic. `docs/coa-target-model.md` is anonymised before commit (E05-REQ-11).
- **INV-5:** holds. The common code changes only vocabularies, `TARGET_MODEL_VERSION` and migration `0006`. The requester rule lives in `coa_paris1`. The stub plugin uses neither old role name and needs no change (AD-50).
- **INV-7:** holds for refreshes. Lost participations are soft-deleted. The `0006` downgrade deletes `requester` rows, as any schema rollback under E01's rollback rule may lose target data.
- **INV-8:** holds by AD-49. Every other key is unchanged.
- **INV-9:** holds by AD-52 and migration `0006`.
- **SC-1:** binary. Checked by the acceptance re-run on a local copy of Paris 1's Oscar (story 5.2).
- **E02 AD-21 cross-tree check:** holds. A requester's `project_key` and `funding_key` come from the same activity.

## Stack

No new dependency.

## Spine impact and deferred

**Spine:** none. The Contract index row for the target model keeps its paths. The model version is in `version.py`.

**Sibling amendments (done with this document, 2026-12-18):**

- E01 tech design: vocabulary table, participation and organisation role column notes, cross-row rules, and a pointer under AD-15 to AD-52.
- E03 tech design: keys table, record rules, flow diagram, and pointers under AD-30 and AD-31 to AD-49 and AD-50.
- [paris1-mapping.md](../../epic-paris1-plugin/paris1-mapping.md): organisation role table, requester note under person roles, participation keys.

**Ticket amendments** (`epic-acceptance-fixes.md`, Notes; Sofia adopts):

- Assumption on the requester key: settled by AD-49, as written.
- Assumption on the requester dates: overridden. A requester participation has no dates (AD-49, user decision 2026-12-18).
- Assumption "no tech design amendment": overridden. The stories cite AD-49 to AD-53.
- E05-REQ-02: settled by AD-51. The rename includes soft-deleted rows. The next refresh rewrites renamed live rows once.
- Done when, line 3: the soft-deleted participations may need the one-run delete guard step (AD-53).

**Deferred to `bmad-build`:** the structure of the participation builder in `coa_paris1`, test fixture rows, and the exact `0006` revision file name suffix.

## Open questions

- How many Paris 1 participations come only from `projectmember`. The developer of story 5.2 counts them on the local copy before the acceptance re-run, to know whether AD-53 applies.

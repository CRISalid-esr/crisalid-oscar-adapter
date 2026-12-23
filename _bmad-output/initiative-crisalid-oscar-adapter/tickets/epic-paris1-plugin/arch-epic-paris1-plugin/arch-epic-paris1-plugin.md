---
title: "Paris 1 plugin — Epic Technical Design"
template: arch-epic
label: "Epic Technical Design"
version: 1.1.0
status: final
created: "2026-12-15"
updated: "2026-12-18"
view: offer
sources:
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/epic-paris1-plugin.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/paris1-mapping.md
  - _bmad-output/initiative-crisalid-oscar-adapter/initiative-crisalid-oscar-adapter.md
  - _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md
  - "Live code: src/coa/oscar, src/coa/plugins, src/coa/target/records.py, tests/plugins/stub, tests/fixtures, pyproject.toml, .github/workflows/ci.yml"
  - "Oscar source, Doctrine entities (local read-only checkout)"
---

# Paris 1 plugin — Epic Technical Design

## Table of Contents

- [Context and inherited spine](#context-and-inherited-spine): epic, OKRs, invariants, binding decisions
- [Codebase grounding](#codebase-grounding): E02 read model and stub, Oscar facts that bind the mapping
- [Story seam contracts](#story-seam-contracts): package layout, settings, scope, keys, mapping constants, read model extension, CI
- [Data schema and migrations](#data-schema-and-migrations): no target schema change
- [Component and state flows](#component-and-state-flows): transform pipeline, failure paths
- [AI and probabilistic boundaries](#ai-and-probabilistic-boundaries): none
- [Invariants and decisions](#invariants-and-decisions): AD-28 to AD-37
- [Stack](#stack): no new dependency
- [Spine impact and deferred](#spine-impact-and-deferred): superseded E02 hand-off, ticket note updates, deferred work
- [Open questions](#open-questions)

## Context and inherited spine

- **Epic:** [Paris 1 plugin and proof of no institution logic](../epic-paris1-plugin.md), requirements E03-REQ-01 to E03-REQ-24. Mapping tables: [paris1-mapping.md](../paris1-mapping.md).
- **Parent:** [initiative](../../../initiative-crisalid-oscar-adapter.md), capability E03.
- **Spine:** [architecture spine](../../../../arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md).
- **Siblings:** [E01 tech design](../../epic-target-model/arch-epic-target-model/arch-epic-target-model.md) (AD-11 to AD-18), [E02 tech design](../../epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md) (AD-19 to AD-27).
- **OKRs:** first institution in the graph (SC-1), configurable freshness (SC-2), nothing institution-specific in the common code (SC-3). All binary. No numeric bounds are set.
- **Invariants:** Oscar read only (INV-1), code, not data (INV-4), generic common code (INV-5), private logic without fork (INV-6), stable identity (INV-8).

**Binding decisions:**

| Decision | What it fixes here |
|---|---|
| Entry-point plugin (AD-2) | Package `coa_paris1` in `institutions/paris1/`, entry point `paris1` |
| Plugin contract (AD-8) | Read model in, Pydantic records out. The plugin writes nothing |
| Stable identity (AD-9) | Keys derived deterministically from Oscar ids: `oscar:<entity>:<id>`, or the AD-30 composite form |
| Graph-shaped vocabularies (AD-11) | The plugin maps statuses and roles, and writes the source label beside each |
| Identifiers as JSONB (AD-14) | Trim values, change nothing else. AD-37 drops empty values |
| Factory returns a snapshot (AD-20) | Settings with prefix `COA_PARIS1_`, read in the factory, not at import |
| Snapshot checked before write (AD-21) | Every `*_key` names a record in the snapshot, `organisation.parent_key` included |
| Read model subset (AD-23) | E03 adds the columns it reads to `coa.oscar` and the fixture schema |
| Stub is a path dependency (AD-27) | `coa_paris1` follows the same pattern |

## Codebase grounding

**This repository (E01 and E02 build):**

- `coa.plugins` exposes `TargetSnapshot`, `InstitutionPlugin`, `PluginFactory` and `load_plugin`. `coa refresh` calls the factory once and `transform` once in one `REPEATABLE READ READ ONLY` session.
- `coa.oscar` already maps every table E03 reads:
  - `activity` (with `status`, `amount`, `oscarnum`, `project_id`, `activitytype_id`, `currency_id`), `activitytype` (`label`, `lft`, `rgt`), `project`, `person` (`ladaplogin`), `organization`;
  - the links `activityperson`, `projectmember`, `activityorganization`, `workpackageperson` (`duration`), `activity_discipline`, `project_discipline`;
  - the lookups `user_role` (`role_id` is the role label), `organizationrole` (`label`), `currency` (`label`, `symbol`), `workpackage`, `discipline`, `contractdocument`, `typedocument`.
- `Organization` lacks three identifier columns the mapping needs: `tvaintra`, `duns`, `ldapsupanncodeentite` (E03-REQ-23).
- `ContractDocument` maps every column E03 reads, `status` and `private` included. The stub ignores `status`.
- `coa_stub` (`tests/plugins/stub/`) is the pattern to follow: own `pyproject.toml`, `uv_build`, entry point in `coa.institutions`, listed in the root `dev` group through `tool.uv.sources`. mypy reaches it through `mypy_path`.
- `FundingRecord.currency` is `str | None`. The `funding.currency` column is `char(3)`, ISO 4217, with `CHECK (amount IS NULL OR currency IS NOT NULL)` (E01).
- **Test pattern:** `tests/integration/test_cli_refresh.py` runs `coa refresh` end to end with `COA_INSTITUTION=stub` on the fixture schema `tests/fixtures/oscar_schema.sql` and synthetic rows `tests/fixtures/oscar_rows.sql`. CI runs ruff, `mypy --strict` and pytest on PostgreSQL 16 and 18.

**Oscar facts that bind the mapping** (Doctrine entities, Oscar 2.15):

- `ActivityType` is a nested set. A type is a descendant of the root when `root.lft < type.lft AND type.rgt < root.rgt` (as in `ActivityTypeRepository`).
- `Activity` status codes and labels are constants in `Activity.php`. They match the companion's status table.
- `contractdocument.status` comes from `AbstractVersionnedDocument`: `1` published, `3` draft, `5` deleted. `location` is `local` or `url`.
- `currency` holds a label, a symbol and a rate. It has no ISO code.
- Role links (`activityperson`, `projectmember`, `activityorganization`), `workpackage` and `workpackageperson` carry `TraitTrackable` `status`. `status = 0` is the legacy soft delete. Their person, organisation, activity and role columns accept null.
- `contractdocument.private` accepts null. Paris 1's Oscar holds `false` on every row and shows no control for it, so `confidential` is `false` at Paris 1 in practice.
- `Organization.php` declares `duns`, `tvaintra` and `ldapSupannCodeEntite` as `type="string", nullable=true`: `varchar(255)`, column `ldapsupanncodeentite`.

## Story seam contracts

**Package layout** (public names only; files inside the package are the build's choice):

| Path | Holds |
|---|---|
| `institutions/paris1/pyproject.toml` | Distribution `coa-paris1`, build backend `uv_build`, entry point `paris1 = "coa_paris1:create_plugin"` |
| `institutions/paris1/src/coa_paris1/` | `create_plugin()`, `Paris1Plugin`, `Paris1Settings`, the mapping constants |
| `tests/institutions/paris1/` | Unit tests of the mapping and an end-to-end refresh with `COA_INSTITUTION=paris1`, on the shared fixtures of `tests/conftest.py` |

The root `pyproject.toml` lists `coa-paris1` in the `dev` group and in a `paris1` group, both through `tool.uv.sources` as a path dependency. Paris 1 installs on the Oscar VM with `uv sync --locked --no-dev --group paris1`. Like the stub, `coa-paris1` declares `dependencies = []`: it runs only beside `crisalid-oscar-adapter`.

**Settings** (`Paris1Settings`, prefix `COA_PARIS1_`, read in `create_plugin()`):

| Setting | Default | Use |
|---|---|---|
| `COA_PARIS1_ROOT_ACTIVITY_TYPES` | `["Subventions", "Appels à projets internes"]` | JSON list of exact root `activitytype` labels. Scope takes the roots and their descendants. `COA_PARIS1_ROOT_ACTIVITY_TYPE` is refused |

**Scope** (E03-REQ-02 to -04). An activity is in scope when all hold:

- `activity.project_id` is not null.
- Its `activitytype` is a root type or a descendant of one.
- Its `status` is a key of the status table (14 values).

Organisation roles come from `activityorganization` only. The plugin does not read `projectpartner` (E03-REQ-18).

**Keys** (E03-REQ-05 to -21, the companion's table plus three derived keys):

| Record | `source_key` |
|---|---|
| project | `oscar:project:<project.id>` |
| work package | `oscar:workpackage:<workpackage.id>` |
| funding | `oscar:activity:<activity.id>` |
| person | `oscar:person:<person.id>` |
| organisation | `oscar:organization:<organization.id>` |
| file version | `oscar:contractdocument:<contractdocument.id>` |
| project participation (merged) | `oscar:participation:<project.id>:<person.id>:<ParticipationRole value>` |
| requester participation (E05 AD-49) | `oscar:participation:<project.id>:<person.id>:requester:<activity.id>` |
| work package participation | `oscar:workpackageperson:<workpackageperson.id>` |
| organisation role | `oscar:activityorganization:<activityorganization.id>` |

**Mapping constants** in `coa_paris1`, as code, not settings: the status table, the project status order, the person role table, the organisation role table, the identifier table (all from [paris1-mapping.md](../paris1-mapping.md)), the funding date status list (E03-REQ-09) and the currency table (AD-33).

**Record rules beyond the companion:**

| Record | Field | Rule |
|---|---|---|
| project | `name`, `acronym`, `code`, `description` | `label`; `acronym` trimmed, null when empty; `code`; `description` |
| project | `status`, `source_status_label` | The highest mapped status in the companion's order. The label is the Oscar label of the lowest status code that gives that status |
| project | `start_date`, `end_date` | Earliest non-null `activity.datestart`, latest non-null `activity.dateend` of its in-scope activities |
| project | `subjects` | Union of project and in-scope activity disciplines, scheme `erc` (AD-36) |
| funding | `project_key`, `name`, `source_status_label` | The activity's project; `activity.label`; the Oscar status label |
| funding | `amount` | `Decimal(str(activity.amount)).quantize(Decimal("0.01"), ROUND_HALF_EVEN)` |
| person | `given_name`, `family_name` | `firstname`, `lastname` |
| organisation | `name`, `short_name`, `type_label`, `country_code`, `city`, `url`, `parent_key` | `fullname`, else `shortname`; `shortname`; the type label; `codepays` in upper case; `city`; `url`; `parent_id` (AD-32) |
| work package | `parent_key`, `code`, `name`, `description`, dates | The activity's project; `code`; `label`; `description`; `datestart`, `dateend` |
| merged participation | `funding_key` | Always null (AD-31) |
| requester participation | all fields | E05 AD-49: one per activity and principal investigator, `funding_key` the activity, no dates |
| merged participation | `start_date`, `end_date` | Earliest start and latest end of the merged links, as calendar days in `COA_OSCAR_TIMEZONE`. A null link date is open-ended and wins. No fallback to activity dates |
| any participation | `source_role_label` | `user_role.role_id` |
| work package participation | `funding_key`, `role`, `planned_hours` | Null (E05 AD-50); the person's mapped role on the activity (AD-31); `Decimal(duration)` |
| organisation role | `project_key`, `funding_key`, `source_role_label`, dates | The activity's project; the activity; `organizationrole.label`; the link's dates as calendar days in `COA_OSCAR_TIMEZONE` |
| file version | `source_path`, `file_name`, `mime_type`, `size_bytes`, `version`, `uploaded_at` | `path`, `filename`, `filetypemime`, `filesize`, `version`, `dateupdoad` |
| file version | `confidential` | `contractdocument.private`. A null becomes `false` (E03-REQ-22) |
| file version | `source_document_type_id`, `source_document_type_label` | `str(typedocument_id)`; `typedocument.label` |

**Read model extension** (E03-REQ-23): `Organization.tvaintra`, `Organization.duns`, `Organization.ldapsupanncodeentite`, `String(255)` nullable (Doctrine `string` without length), added to `coa.oscar` and `tests/fixtures/oscar_schema.sql` together (AD-23).

**CI** (E03-REQ-24): the existing job runs pytest on `tests/`, which holds the Paris 1 tests. ruff covers `institutions/`. mypy adds `institutions/paris1/src` to `files` and `mypy_path`. Both end-to-end refreshes, `stub` and `paris1`, run on PostgreSQL 16 and 18.

## Data schema and migrations

E03 adds no table, column or migration to the intermediate database. `TARGET_MODEL_VERSION` stays unchanged.

The only schema change is test-side: three columns in `tests/fixtures/oscar_schema.sql` (Story seam contracts, read model extension). Paris 1 fixture rows are synthetic and live in `tests/institutions/paris1/` (INV-4).

## Component and state flows

`transform` is one pure pass over the read-only session. Persons and organisations come last, from what the other records reference.

```mermaid
flowchart TD
  A[Resolve each root activitytype by label] -->|0 or 2+ matches| F[raise: transform fails, run exits 1, nothing written]
  A --> B[In-scope activities: project, type subtree, mapped status]
  B --> L[Log count of activities left out per unmapped status]
  B --> P[Projects: one per Oscar project, status, dates, subjects]
  B --> FU[Fundings: one per activity]
  B --> WP[Work packages and their participations]
  B --> PA[Merged participations: activityperson only, E05 AD-50]
  B --> RQ[Requester participations: principal investigators per activity, E05 AD-49]
  B --> OR[Organisation roles: activityorganization]
  B --> FV[File versions: local, status not 5]
  RQ --> CL
  PA --> CL[Closure: referenced persons; referenced organisations plus parent chain]
  WP --> CL
  OR --> CL
  CL --> S[TargetSnapshot, records sorted by source_key]
```

**Failure paths:**

- A root label matches no type or several types: `transform` raises, `coa refresh` marks the run `failed` and writes nothing (E02 AD-24).
- An invalid `COA_PARIS1_*` setting: the factory raises inside the run, so `coa refresh` exits 1 with a `failed` run row, not 2.
- An organisation parent cycle in Oscar: the plugin breaks it (AD-32) and logs the organisation key.
- An unmapped activity status: the activity leaves scope. The plugin logs one line per status code with its count, never activity content.
- An unmapped currency: the plugin sets `amount` and `currency` to null and logs each label once with its count (AD-33).
- An unmapped person or organisation role, a `status = 0` row or a null link column: the row leaves scope, silently (AD-37).

## AI and probabilistic boundaries

None. E03 adds no probabilistic component. E04 owns extraction.

## Invariants and decisions

Local IDs continue above E02's AD-27.

### AD-28 — `coa_paris1` is a path dependency with its own group
- **Binds:** E03
- **Prevents:** a Paris 1 plugin that only works from inside `coa`; the stub and Paris 1 diverging in packaging.
- **Rule:** `coa_paris1` lives in `institutions/paris1/` with its own `pyproject.toml` and entry point `paris1`.
- **Rule:** The Paris 1 tests live in `tests/institutions/paris1/`, so they use the shared fixtures of `tests/conftest.py`.
- **Rule:** The root `pyproject.toml` lists `coa-paris1` in the `dev` group and in a `paris1` group, from its path.
- **Rule:** From `coa`, `coa_paris1` imports only `coa.oscar`, `coa.target` records and vocabularies, and `coa.plugins`.
- **Rule:** Nothing in `src/coa/` imports `coa_paris1` or names a Paris 1 value (INV-5).

### AD-29 — Scope is an allow list
- **Binds:** E03
- **Prevents:** an activity with a new or legacy status entering scope with no mapped status.
- **Rule:** An activity is in scope only when its status is one of the 14 mapped statuses, its type is in the root subtree, and its project is not null.
- **Rule:** The plugin finds the root type by the label `COA_PARIS1_ROOT_ACTIVITY_TYPE`.
- **Rule:** IF zero or several `activitytype` rows have that label, THEN `transform` raises and names the label.
- **Rule:** For activities with a project and a type in the root subtree, the plugin logs each status code that is neither mapped nor excluded by E03-REQ-03, with its count.
- **Rule:** The plugin logs a null status as `null`.
- **Why:** The six excluded statuses become implicit. A status Oscar adds later stays out until the plugin maps it.
- **Amended by:** E05-REQ-13 to -22 (2026-12-23): several root types, from `COA_PARIS1_ROOT_ACTIVITY_TYPES`, each label matching exactly one row; the plugin also logs, per type label, the count of activities only their type leaves out.

### AD-30 — Derived keys from Oscar ids and the mapped role
- **Binds:** E03
- **Prevents:** spurious delete and create pairs when links change; key collisions between merged and work package participations (INV-8).
- **Rule:** A merged participation has the key `oscar:participation:<project.id>:<person.id>:<role>`, with `role` the `ParticipationRole` value.
- **Rule:** A work package participation has the key `oscar:workpackageperson:<id>`.
- **Rule:** An organisation role has the key `oscar:activityorganization:<id>`.
- **Amended by:** E05 AD-49 adds the requester key (2026-12-18).

### AD-31 — Participations merge per project, person and role
- **Binds:** E03
- **Prevents:** a participation whose shape changes when a second activity appears; duplicate contributions in the graph.
- **Rule:** The plugin merges the mapped `activityperson` links of the project's in-scope activities into one participation per person and role.
- **Rule:** A merged participation has no `funding_key`.
- **Rule:** A work package participation takes the person's mapped role on the work package's activity. IF the person has several mapped roles there, THEN the plugin takes the first in the order `principal_investigator`, `project_manager`, `project_member`.
- **Rule:** IF the person has no mapped role on that activity, THEN the plugin leaves the work package participation out.
- **Rule:** A work package participation has no `funding_key`.
- **Amended by:** E05 AD-50 (2026-12-18): `projectmember` links are no longer merged, and only requester participations carry a `funding_key`.

### AD-32 — Persons and organisations are the closure of references
- **Binds:** E03
- **Prevents:** a snapshot rejected for a dangling `person_key`, `organisation_key` or `organisation.parent_key` (E02 AD-21); the whole Oscar directory in the target.
- **Rule:** The plugin returns one person record for each person that a returned participation references.
- **Rule:** The plugin returns one organisation record for each organisation that a returned organisation role references.
- **Rule:** The plugin also returns every ancestor of a returned organisation through `parent_id`.
- **Rule:** IF the parent chain of an organisation repeats an organisation, THEN the plugin sets `parent_key` to null on the organisation that closes the cycle.
- **Rule:** The organisation that closes the cycle is the one with the lowest Oscar id, so the break is deterministic.

### AD-33 — Currency maps to ISO 4217 in the plugin
- **Binds:** E03
- **Prevents:** a refresh failing on `CHECK (amount IS NULL OR currency IS NOT NULL)` or on `char(3)`; a breaking change to the target model.
- **Rule:** `coa_paris1` holds a fixed table from Oscar `currency.label` to ISO 4217 code.
- **Rule:** IF the activity's currency label is not in the table, THEN the plugin sets `amount` and `currency` to null.
- **Rule:** The plugin logs each unmapped currency label once, with its count.
- **Rule:** IF the activity has no currency and has an amount, THEN the plugin sets `amount` and `currency` to null.
- **Why:** This overrides the epic's Note that currency keeps the Oscar label. E01 settled `currency` as ISO 4217.

### AD-34 — File versions: local and not deleted
- **Binds:** E03, E04
- **Prevents:** E04 reading a deleted Oscar file version or a URL.
- **Rule:** The plugin returns a file version for each `contractdocument` of an in-scope activity with `location = 'local'` and `status` other than `5`.
- **Rule:** The plugin returns draft file versions (`status = 3`).
- **Rule:** The plugin keeps every document type (E03-REQ-21). E04 filters by `COA_EXTRACT_DOCUMENT_TYPES`.

### AD-35 — Mapping tables are code
- **Binds:** E03
- **Prevents:** a mapping that differs between environments without a commit; settings that encode institution meaning.
- **Rule:** The status, role, identifier and currency tables are constants in `coa_paris1`.
- **Rule:** Only the root activity type label is a setting, because its row is data that each Oscar copy holds.
- **Amended by:** E05-REQ-13 to -22 (2026-12-23): the setting is a JSON list of root labels, `COA_PARIS1_ROOT_ACTIVITY_TYPES`; the old name is refused.

### AD-36 — Disciplines become `erc` subjects
- **Binds:** E03
- **Prevents:** duplicate subjects when a discipline is on the project and its activities.
- **Rule:** The plugin gives a project one `erc` subject per distinct discipline of the project and its in-scope activities.
- **Rule:** The plugin splits the Oscar label into a leading ERC code and the rest. IF the label has no leading code, THEN `code` is null and `label` is the whole label.
- **Rule:** IF nothing follows the code, THEN `label` is the whole Oscar label [ASSUMPTION: the build checks the Paris 1 label form, for example `SH1 ...`, against the wiki].

### AD-37 — Dirty Oscar rows leave scope, not the run
- **Binds:** E03
- **Prevents:** keys such as `oscar:person:None`; legacy deleted links in the target; empty identifiers IKG cannot match.
- **Rule:** The plugin ignores `activityperson`, `projectmember`, `activityorganization`, `workpackage` and `workpackageperson` rows with `status = 0`, Oscar's legacy deletes.
- **Rule:** The plugin ignores a link row whose person, organisation, activity, project, work package or role is null.
- **Rule:** The plugin leaves out an identifier whose value is null or empty after trimming.
- **Rule:** Activities, persons and organisations keep no `status = 0` filter. Activity scope follows AD-29.

**Invariant check:**

- **INV-1:** holds. The plugin reads through `oscar_session()` only.
- **INV-4:** holds. Fixtures are synthetic. The mapping tables hold Oscar reference labels, no records.
- **INV-5:** holds by AD-28. The Paris 1 rules stay in `coa_paris1`. The stub job still runs.
- **INV-6:** holds by AD-28. `coa_paris1` loads through `coa.institutions`.
- **INV-8:** holds by AD-30 and the companion keys. AD-32 keeps the snapshot free of parent cycles.
- **SC-1, SC-2, SC-3:** binary. SC-1 and SC-2 are checked against a local copy of Paris 1's Oscar (epic Decision, 2026-12-15). SC-3 is the CI job (E03-REQ-24).

## Stack

No new dependency. `coa-paris1` declares `dependencies = []`, as the stub does.

## Spine impact and deferred

**Spine amendments:**

- **Operational envelope, Refresh interval:** record twice the duration of the first full Paris 1 refresh once measured (epic Done when).
- **Contract index:** none. `coa_paris1` consumes contracts; it defines none.

**E02 tech design amendment:** the hand-off "the Paris 1 plugin builds a project for each activity without project" is superseded. Such activities are out of scope (epic Decision, 2026-12-15).
- The hand-off "the plugin decodes `activity.numbers` for funding identifiers" is superseded. The plugin does not read `activity.numbers` (epic Decision, 2026-12-15).

**Ticket amendments** (`epic-paris1-plugin.md`, Notes):

- **E03-REQ-03:** the scope is an allow list of the 14 mapped statuses (AD-29). The six listed statuses stay out.
- "Subvention" root: settled by AD-29, a label setting.
- Currency: the Note "keeps the Oscar currency label" is overridden by AD-33.
- `funding_key` on merged participations: settled by AD-31, always null.
- Project-level person roles: kept and merged (AD-31). Dropped by E05 AD-50 (2026-12-18).
- Dates from `activity.datestart` and `dateend`: kept.

**Deferred to `bmad-build`:** files inside `coa_paris1`, the content of the currency table, synthetic fixture rows, the discipline label parser, logging field names, and the CI job layout.

## Open questions

- Which currency labels Paris 1's Oscar holds, to fill the AD-33 table. The developer checks them read-only on a local Oscar copy during the build. Only the labels enter the repository.
- The shortest refresh interval. Measured on the first full Paris 1 refresh against a local copy of Paris 1's Oscar (spine Open questions).

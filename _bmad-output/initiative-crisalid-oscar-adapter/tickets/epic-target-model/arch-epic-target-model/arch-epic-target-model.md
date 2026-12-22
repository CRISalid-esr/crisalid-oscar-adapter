---
title: "Target model — Epic Technical Design"
template: arch-epic
label: "Epic Technical Design"
version: 1.1.0
status: final
created: "2026-12-06"
updated: "2026-12-18"
sources:
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/epic-target-model.md
  - _bmad-output/initiative-crisalid-oscar-adapter/initiative-crisalid-oscar-adapter.md
  - _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md
  - _bmad-output/brief-crisalid-oscar-adapter/brief-crisalid-oscar-adapter.md
  - docs/intent.md
  - "https://www.esup-portail.org/wiki/spaces/ESUPCRISalid/pages/1676804099/Mod%C3%A9lisation+des+projets"
  - "https://www.esup-portail.org/wiki/spaces/ESUPCRISalid/pages/1814593557/Ajout+des+donn%C3%A9es+OSCAR+Paris+1+dans+IKG+-+Projects+contributions+fundings"
  - "https://www.esup-portail.org/wiki/spaces/ESUPCRISalid/pages/1779662868/Fusion+des+organisations+venues+d+OSCAR"
  - "crisalid-ikg: app/models/identifier_types.py (OrganizationIdentifierType, PersonIdentifierType), app/graph/neo4j/queries/create_source_organization.cypher"
  - "Oscar source, Doctrine entities (local read-only checkout)"
---

# Target model — Epic Technical Design

## Table of Contents

- [Context and inherited spine](#context-and-inherited-spine): epic, OKR, invariants, binding spine decisions
- [Codebase grounding](#codebase-grounding): empty repo, graph model, IKG code, Oscar entities
- [Story seam contracts](#story-seam-contracts): record types, vocabularies, settings, module layout
- [Data schema and migrations](#data-schema-and-migrations): ER diagram, every table and column, migration sequence, CDB grant
- [Invariants and decisions](#invariants-and-decisions): AD-11 to AD-18
- [Stack](#stack): no new dependencies
- [Spine impact and deferred](#spine-impact-and-deferred): ticket and spine amendments, deferred work

## Context and inherited spine

- **Epic:** [Target model](../epic-target-model.md), requirements E01-REQ-01 to E01-REQ-11.
- **Parent:** [initiative](../../../initiative-crisalid-oscar-adapter.md), capability E01.
- **Spine:** [architecture spine](../../../../arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md).
- **OKR:** first institution in the graph (SC-1). Passable: Paris 1 in-scope projects visible in the graph through CDB. No numeric bounds are set.
- **Invariants:**
  - one exposed surface (INV-3);
  - code, not data (INV-4);
  - soft deletes (INV-7);
  - stable identity (INV-8);
  - versioned contract (INV-9).

**Binding spine decisions:**

| Spine decision | What it fixes here |
|---|---|
| COA owns the target model (AD-1) | PostgreSQL tables, owned and migrated by COA. CDB reads nothing else |
| Change detection by fingerprint (AD-3) | Fingerprints exclude bookkeeping and extraction columns. The `fingerprint` column holds a SHA-256 |
| Soft deletes (AD-4) | `deleted_at`. `updated_at` changes only on a real change |
| LLM extraction (AD-6) | E04 adds the description extraction columns to `project`. `file_version` is a target table and carries the Oscar document type |
| Plugin contract (AD-8) | The plugin returns Pydantic records. Only the common code writes them |
| Stable identity (AD-9) | `(source_system, source_key)` unique per table, `source_key` of the form `oscar:<entity>:<id>` |
| Versioned target model (AD-10) | Semver in `coa_meta`. The contract covers schema `coa`. Internal tables go in `coa_internal` |

## Codebase grounding

- **This repository:** no code yet. E01 creates the `src/` scaffold, `pyproject.toml`, CI and the `coa.target` module from the spine's structural seed. There are no existing conventions to follow.
- **Graph project model** (wiki "Modélisation des projets"):
  - Project is the top level. WorkPackage and Task are Projects linked by `IS_PART_OF` to a parent, with a `code`.
  - Funding has its own dates. Application carries a status. The project status is derived from the applications.
  - Contribution links a person or an organisation to a project, with a `type` (work or infrastructure), a role and dates.
  - Funders are not contributors. They attach through `PROVIDES` (Funding) and `IS_ADDRESSEE_OF {position}` (Application).
  - Disciplines are `Concept:ErcDiscipline` nodes, linked by `HAS_SUBJECT`.
  - Organisations from Oscar become SourceOrganisations.
  - ProjectDocument carries `title`, `type`, `mime_type`, `size`, `upload_date` and `confidential`.
- **Paris 1 mapping** (wiki "Ajout des données OSCAR Paris 1 dans IKG"):
  - One Oscar `project` gives one Project. One `activity` gives one Funding and one Application.
  - Person roles map to `principal_investigator`, `project_member` and `project_manager`.
  - Organisation roles map to `funder`, `co_funder`, `coordinator`, `beneficiary`, `associated_partner`, `affiliated_entity`, `subcontractor`, `host_institution` and `managing_institution`.
  - Project and funding statuses come from status maps on `activity.status`.
  - Persons are matched on `ladaplogin`.
  - Planned hours on a work package (`workpackageperson.duration`) feed the Contribution.
- **IKG code:**
  - `SourceOrganization` holds a list of `{type, value}` identifiers.
  - `OrganizationIdentifierType` gives `idref`, `ror`, `nns` (RNSR), `local`, `uai`, `siren`, `siret`, `wikidata`, `scopus`, `hal`, `openalex`, `isni` and `viaf`.
  - `PersonIdentifierType` gives `orcid`, `idref`, `idhals`, `idhali`, `scopus`, `local` and `eppn`.
  - IKG has no Project or Funding query yet.
- **Organisation matching** (wiki "Fusion des organisations venues d'OSCAR"):
  - Matching uses LDAP id, RNSR, UAI (stored in Oscar's `code` at Paris 1), SIRET/SIREN and the intra-EU VAT number, plus city and website as weak hints.
  - The matching itself is outside COA (initiative non-goal).
- **Oscar entities** that bind the target columns:
  - The role that counts on `activityperson`, `projectmember`, `activityorganization` and `projectpartner` is `roleobj_id`. The `role` text column is legacy.
  - `activity` dates (`datestart`, `dateend`, `datesigned`) are SQL `date`. Role dates are `timestamp` without time zone.
  - `activity.amount` is `float`. `currency` has a label and a symbol but no ISO code.
  - `organization` carries `siret`, `rnsr`, `code`, `tvaintra`, `duns`, `labintel`, `ldapsupanncodeentite`, `codepays` (alpha-2) and `parent_id`. It has no ROR column.
  - `person` has `ladaplogin` and `codeldap`, and no ORCID column.
  - `contractdocument` carries `grant_id` (the activity), `typedocument_id`, `filename`, `filetypemime`, `filesize`, `version`, `dateupdoad`, `private`, and `path` relative to `paths.document_oscar`.

## Story seam contracts

`coa.target` is the contract between this epic, E02 (refresh), E03 (Paris 1 plugin) and E04 (extraction). It holds no logic beyond types, tables and migrations.

**Module layout:**

| Path | Holds |
|---|---|
| `src/coa/target/records.py` | The seven `<Entity>Record` Pydantic models, `Identifier` and `Subject` |
| `src/coa/target/vocab.py` | `StrEnum` vocabularies: kinds, statuses, roles, identifier types |
| `src/coa/target/tables.py` | SQLAlchemy Core `Table` objects on one `MetaData`, schemas `coa` and `coa_internal` |
| `src/coa/target/version.py` | `TARGET_MODEL_VERSION`, the semver string the head migration writes |
| `src/coa/target/migrations/` | Alembic environment and revisions |

**Record rules (AD-16):**

- Each record holds `source_key`, the business columns of its table, and the `*_key` references to other records.
- A record holds no `source_system`, `created_at`, `updated_at`, `deleted_at` or `fingerprint`. `coa.sync` writes those.
- Records use `model_config = ConfigDict(frozen=True, extra="forbid")`.
- Vocabulary fields use the `vocab.py` enums. Calendar dates are `datetime.date`. Instants are timezone-aware `datetime`.
- Money is `Decimal`.

| Record | Table | Required fields besides `source_key` |
|---|---|---|
| `ProjectRecord` | `project` | `kind`, `name` |
| `FundingRecord` | `funding` | `project_key` |
| `PersonRecord` | `person` | none |
| `OrganisationRecord` | `organisation` | none |
| `ParticipationRecord` | `participation` | `project_key`, `person_key`, `role` |
| `OrganisationRoleRecord` | `organisation_role` | `project_key`, `organisation_key`, `role` |
| `FileVersionRecord` | `file_version` | `funding_key`, `source_path` |

`Identifier` is `{type: str, value: str}`. Its `type` is an `OrganisationIdentifierType`, `PersonIdentifierType` or `FundingIdentifierType` value, depending on the record.

`Subject` is `{scheme: SubjectScheme, code: str | None, label: str}`.

**Required fields follow the source.** A target column is `NOT NULL` only where Oscar guarantees a value (`project.label`, `contractdocument.path`) or where the plugin builds the value (keys, kind, role). Every other business column accepts null, so a missing Oscar value never fails a refresh.

**Cross-row rules the plugin keeps** (not enforced by the database):

- The project of a row's `funding_key` is the row's `project_key` or an ancestor of it.
- The plugin sets `funding_key` on every `funder` and `co_funder` row.
- A work package participation takes the person's role on the activity (Paris 1 mapping wiki).
- The plugin sets `funding_key` on `requester` participations only (E05 AD-50).

**Vocabularies** (`vocab.py`, mirrored by `CHECK` constraints, AD-15):

| Enum | Values |
|---|---|
| `ProjectKind` | `project`, `work_package`, `task` |
| `ProjectStatus` | `in_preparation`, `awaiting_start`, `ongoing`, `completed`, `aborted` |
| `FundingStatus` | `planned`, `requested`, `granted`, `not_granted`, `ongoing`, `completed`, `terminated` |
| `ParticipationRole` | `principal_investigator`, `project_member`, `project_manager`, `requester` (0.3.0, E05 AD-49) |
| `OrganisationRoleType` | `funder`, `co_funder`, `coordinator`, `beneficiary`, `associated_partner`, `affiliated_entity`, `subcontractor`, `host_structure`, `managing_structure` (renamed from `host_institution`, `managing_institution` in 0.3.0, E05 AD-51) |
| `OrganisationIdentifierType` | IKG values (`idref`, `ror`, `nns`, `local`, `uai`, `siren`, `siret`, `wikidata`, `scopus`, `hal`, `openalex`, `isni`, `viaf`) plus `vat` and `duns` |
| `PersonIdentifierType` | IKG values (`orcid`, `idref`, `idhals`, `idhali`, `scopus`, `local`, `eppn`) |
| `FundingIdentifierType` | `grant_number` (the funder's number), `local` (an institution number) |
| `SubjectScheme` | `erc` (ERC disciplines), `local` (the institution's own discipline list), `keyword` |

The vocabularies come from the Paris 1 mapping wiki. They are the common lists for every institution.

**Indicative Paris 1 identifier mapping** (E03 owns the final mapping):

| Oscar column | Identifier type |
|---|---|
| `organization.siret` | `siret` |
| `organization.rnsr` | `nns` |
| `organization.code` | `uai`, `nns` or `local`, by format (Paris 1) |
| `organization.tvaintra` | `vat` |
| `organization.duns` | `duns` |
| `organization.ldapsupanncodeentite` | `local` |
| `person.ladaplogin` | `local` |

**Settings that E01 introduces** (prefix `COA_`, `pydantic-settings`). E02 introduces `COA_OSCAR_TIMEZONE`, and E04 introduces `COA_EXTRACT_DOCUMENT_TYPES`:

| Setting | Use |
|---|---|
| `COA_TARGET_DATABASE_URL` | Owner connection to the intermediate database, for Alembic and `coa.sync` |
| `COA_CDB_ROLE` | Name of the existing CDB role that the migrations grant read access to |
| `COA_SOURCE_SYSTEM` | The `source_system` value, for example `oscar-paris1`. `coa.sync` writes it on every row (AD-16) |

## Data schema and migrations

```mermaid
erDiagram
  PROJECT |o--o{ PROJECT : "parent_key"
  PROJECT ||--o{ FUNDING : "project_key"
  PROJECT ||--o{ PARTICIPATION : "project_key"
  PROJECT ||--o{ ORGANISATION_ROLE : "project_key"
  FUNDING |o--o{ PARTICIPATION : "funding_key"
  FUNDING |o--o{ ORGANISATION_ROLE : "funding_key"
  FUNDING ||--o{ FILE_VERSION : "funding_key"
  PERSON ||--o{ PARTICIPATION : "person_key"
  ORGANISATION ||--o{ ORGANISATION_ROLE : "organisation_key"
  ORGANISATION |o--o{ ORGANISATION : "parent_key"
```

**Bookkeeping columns, on every table in `coa` except `coa_meta`:**

| Column | Type | Rule |
|---|---|---|
| `id` | `bigint generated always as identity` | Primary key, internal. CDB does not join on it |
| `source_system` | `text not null` | AD-9 |
| `source_key` | `text not null` | AD-9. `unique (source_system, source_key)` |
| `created_at` | `timestamptz not null default now()` | |
| `updated_at` | `timestamptz not null default now()` | AD-4 |
| `deleted_at` | `timestamptz null` | AD-4 |
| `fingerprint` | `char(64) not null` | Hex SHA-256 (AD-3) |

Each table also has an index on `(source_system, updated_at)`, for CDB reads of the rows changed since its last run.

**References (AD-12).** Each `<x>_key` column holds the `source_key` of the referenced row. It carries a composite foreign key `(source_system, <x>_key)` to `<x>(source_system, source_key)`, declared `DEFERRABLE INITIALLY DEFERRED` with `ON DELETE RESTRICT`. PostgreSQL checks `RESTRICT` at once, even on a deferrable key. The referenced `unique (source_system, source_key)` stays non-deferrable. Each reference column has an index on `(source_system, <x>_key)` for CDB joins.

**`project`**

| Column | Type | Notes |
|---|---|---|
| `parent_key` | `text null` | Set for work packages and tasks |
| `kind` | `text not null` | `ProjectKind` |
| `code` | `text null` | For example `WP3` |
| `name` | `text not null` | |
| `acronym` | `text null` | |
| `description` | `text null` | Oscar-derived. E04 adds the extraction columns beside it |
| `status` | `text null` | `ProjectStatus` |
| `source_status_label` | `text null` | The source label before mapping |
| `start_date`, `end_date` | `date null` | AD-13 |
| `subjects` | `jsonb not null default '[]'` | List of `Subject`. Disciplines use scheme `erc` or `local` |

**`funding`**: one row per funding application and its award (Oscar: one activity).

| Column | Type | Notes |
|---|---|---|
| `project_key` | `text not null` | |
| `name` | `text null` | |
| `status` | `text null` | `FundingStatus`. Also carries the application outcome |
| `source_status_label` | `text null` | |
| `start_date`, `end_date` | `date null` | |
| `amount` | `numeric(18,2) null` | |
| `currency` | `char(3) null` | ISO 4217. `CHECK (amount IS NULL OR currency IS NOT NULL)` |
| `identifiers` | `jsonb not null default '[]'` | `[{type, value}]`, `FundingIdentifierType` |

Application is folded into `funding`: one row carries both the application and the award.

**`person`**

| Column | Type | Notes |
|---|---|---|
| `given_name` | `text null` | |
| `family_name` | `text null` | |
| `identifiers` | `jsonb not null default '[]'` | `PersonIdentifierType`. Paris 1 puts the login in `local` |

`person` holds no email or phone. The graph already holds persons and matches them on identifiers, so COA keeps no extra personal data.

**`organisation`**

| Column | Type | Notes |
|---|---|---|
| `parent_key` | `text null` | Oscar `parent_id`, for example a lab's supervising body |
| `name` | `text null` | Oscar `fullname`. The plugin may fall back to `shortname` |
| `short_name` | `text null` | |
| `type_label` | `text null` | Source type label, not mapped |
| `country_code` | `char(2) null` | ISO 3166-1 alpha-2 |
| `city` | `text null` | Weak matching hint |
| `url` | `text null` | Weak matching hint |
| `identifiers` | `jsonb not null default '[]'` | `OrganisationIdentifierType`, AD-14 |

**`participation`**: a person's role on a project, optionally through one funding.

| Column | Type | Notes |
|---|---|---|
| `project_key` | `text not null` | The project, work package or task |
| `funding_key` | `text null` | Set on `requester` rows only (E05 AD-50) |
| `person_key` | `text not null` | |
| `role` | `text not null` | `ParticipationRole` |
| `source_role_label` | `text null` | |
| `start_date`, `end_date` | `date null` | |
| `planned_hours` | `numeric(10,2) null` | Work package planned hours |

**`organisation_role`**: an organisation's role on a project, optionally through one funding.

| Column | Type | Notes |
|---|---|---|
| `project_key` | `text not null` | |
| `funding_key` | `text null` | The plugin sets it for `funder` and `co_funder` |
| `organisation_key` | `text not null` | |
| `role` | `text not null` | `OrganisationRoleType` |
| `source_role_label` | `text null` | |
| `start_date`, `end_date` | `date null` | |

**`file_version`**: one attached file version (Oscar: one `contractdocument` row, AD-6).

| Column | Type | Notes |
|---|---|---|
| `funding_key` | `text not null` | |
| `file_name` | `text null` | |
| `mime_type` | `text null` | |
| `size_bytes` | `bigint null` | |
| `version` | `integer null` | |
| `uploaded_at` | `timestamptz null` | |
| `confidential` | `boolean not null default false` | Oscar `private` |
| `source_document_type_id` | `text null` | Oscar `typedocument_id`, matched against `COA_EXTRACT_DOCUMENT_TYPES` |
| `source_document_type_label` | `text null` | |
| `source_path` | `text not null` | Path relative to the source document root, read by E04 |

**`coa_meta`**: one row.

| Column | Type | Notes |
|---|---|---|
| `id` | `smallint primary key` | `CHECK (id = 1)` |
| `model_version` | `text not null` | Semver |
| `migrated_at` | `timestamptz not null` | |

**No business constraints on dates or amounts.** No `CHECK (end_date >= start_date)` or positive-amount check is added. Oscar data can be inconsistent, and a refresh must not fail on dirty source values.

**Migration sequence:**

1. `0001_schemas`: create `coa` and `coa_internal`. Alembic keeps its version table in `coa_internal`.
2. `0002_coa_meta_and_grant`: create `coa_meta`. Grant the CDB role read access and set default privileges (AD-18). Its downgrade revokes both.
3. `0003_target_tables`: create the seven target tables in dependency order: `organisation`, `person`, `project`, `funding`, `participation`, `organisation_role`, `file_version`. Write `model_version`.

Every later migration that changes schema `coa` updates `coa_meta.model_version` to `TARGET_MODEL_VERSION` (AD-17).

**Rollback.** Each revision has a `downgrade`. Downgrading below `0003` drops target data. The intermediate database can be rebuilt by one full refresh, apart from extraction data (spine Structural seed). v1 has no production downgrade runbook.

**Tests that hold the schema:**

- `alembic upgrade head` on an empty PostgreSQL testcontainer, in CI on PostgreSQL 16 and 18 (E01-REQ-09), then `downgrade base`, then `upgrade head` again.
- After `upgrade head`, Alembic autogenerate against `tables.py` metadata finds no difference.
- Every vocabulary `CHECK` constraint lists exactly the `StrEnum` values.
- `coa_meta.model_version` equals `TARGET_MODEL_VERSION`.
- Connected as the CDB role: `SELECT` on each `coa` table succeeds. `INSERT`, `UPDATE`, `DELETE`, `TRUNCATE` and any access to `coa_internal` fail.
- A table that a later test revision adds to `coa` is readable by the CDB role.
- A second row with the same `(source_system, source_key)` fails in each target table.

## Invariants and decisions

### AD-11 — Graph-shaped target tables with mapped vocabularies
- **Binds:** E01, E02, E03, E04
- **Prevents:** Oscar or institution meaning leaking into CDB; a per-institution CDB mapping.
- **Rule:** The target tables follow the graph project model: projects with sub-projects, fundings, person participations, organisation roles, file versions.
- **Rule:** The plugin maps kinds, statuses and roles to the target vocabularies. The plugin writes the source label beside each mapped value.
- **Why:** SC-1 asks for one model whatever the institution. The graph model is the target CDB transforms into.

### AD-12 — References by source key with composite foreign keys
- **Binds:** E01, E02, E03
- **Prevents:** id lookups in the plugin; dangling references; CDB joins on internal ids.
- **Rule:** A reference column `<x>_key` holds the referenced row's `source_key`. A composite foreign key on `(source_system, <x>_key)` enforces the reference.
- **Rule:** Foreign keys are `DEFERRABLE INITIALLY DEFERRED` and `ON DELETE RESTRICT`.
- **Rule:** `coa.sync` writes each referenced `person` row before or in the same transaction as the rows that reference it.
- **Rule:** `coa.sync` writes each referenced `organisation` row before or in the same transaction as the rows that reference it.

### AD-13 — Calendar dates as `date`, instants as `timestamptz`
- **Binds:** E01, E02, E03, E04
- **Prevents:** a calendar date shifting by one day when stored as UTC midnight.
- **Rule:** Start dates, end dates and other calendar days use type `date`. Bookkeeping times and upload times use `timestamptz` in UTC.
- **Rule:** COA converts an Oscar `timestamp` to a calendar day in the zone `COA_OSCAR_TIMEZONE`.
- **Rule:** COA reads an Oscar `timestamp` as local time in `COA_OSCAR_TIMEZONE` when it fills a `timestamptz` column.
- **Why:** Oscar stores activity dates as SQL `date`. Midnight `Europe/Paris` is 23:00 UTC on the day before. This decision amends E01-REQ-07.

### AD-14 — Identifiers as a typed JSONB list
- **Binds:** E01, E03
- **Prevents:** an identifier column per scheme; a child table with its own bookkeeping; CDB reshaping identifiers for the graph.
- **Rule:** `organisation`, `person` and `funding` hold their identifiers in one `identifiers` column of type `jsonb`, a list of `{type, value}` objects.
- **Rule:** `type` takes a value of the table's identifier vocabulary. The organisation and person vocabularies extend IKG's `OrganizationIdentifierType` and `PersonIdentifierType`.
- **Rule:** The plugin trims whitespace from identifier values and changes nothing else. CDB or the graph does the matching.

### AD-15 — Closed vocabularies mirrored by CHECK constraints
- **Binds:** E01, E02, E03
- **Prevents:** free-text drift in role, status and kind columns; Python and the database disagreeing.
- **Rule:** Each vocabulary is a `StrEnum` in `coa.target.vocab`. A `CHECK` constraint on its column lists the same values.
- **Rule:** Adding a value is a minor version bump. Removing or renaming a value is a major version bump. Below 1.0.0, E05 AD-52 applies.
- **Rule:** The Pydantic record validates the `type` of each JSONB identifier and the `scheme` of each subject. No `CHECK` constraint does.

### AD-16 — Records carry business data only
- **Binds:** E01, E02, E03
- **Prevents:** plugins setting bookkeeping; two places that compute `source_system`.
- **Rule:** An `<Entity>Record` holds `source_key`, references and business fields. A record holds no bookkeeping field and no `source_system`.
- **Rule:** `coa.sync` writes `source_system` from `COA_SOURCE_SYSTEM`. `coa.sync` computes `fingerprint` from the record alone.

### AD-17 — One Alembic history, version row in `coa_meta`
- **Binds:** E01, E02, E04
- **Prevents:** branching migration heads across epics; a schema change without a version change.
- **Rule:** All epics add revisions to one linear Alembic history in `src/coa/target/migrations/`. The history has one head.
- **Rule:** Alembic keeps its version table in `coa_internal`.
- **Rule:** A revision that changes schema `coa` sets `coa_meta.model_version` to `TARGET_MODEL_VERSION`. A test checks the value at head.

### AD-18 — CDB read access granted by migration
- **Binds:** E01, E02, E04
- **Prevents:** CDB reading internal tables or writing to the target model (INV-3).
- **Rule:** The migrations grant the role `COA_CDB_ROLE` `USAGE` on schema `coa` and `SELECT` on its tables. The migrations grant it nothing on `coa_internal`.
- **Rule:** Every migration runs as the owner role of `COA_TARGET_DATABASE_URL`.
- **Rule:** Migration `0002` runs `ALTER DEFAULT PRIVILEGES FOR ROLE <owner> IN SCHEMA coa GRANT SELECT ON TABLES TO <COA_CDB_ROLE>`.
- **Rule:** IF the role `COA_CDB_ROLE` does not exist, THEN the migration fails and names the missing role.
- **Why:** `USAGE` on the schema is needed to read its tables. `USAGE` gives no data privilege.

**Invariant check:**

- **INV-3:** holds by AD-18.
- **INV-4:** the schema holds no data. Test fixtures are synthetic.
- **INV-7:** holds. `ON DELETE RESTRICT`, and COA never issues `DELETE` on `coa`.
- **INV-8:** holds by the unique pair and AD-16.
- **INV-9:** holds by AD-17.
- **SC-1:** has no numeric bound.

## Stack

E01 pins the spine's stack in `pyproject.toml` and `uv.lock`. It adds no dependency beyond the spine.

## Spine impact and deferred

**Ticket and spine amendments:**

- **E01-REQ-07 (ticket):** replace "every date as `timestamptz` in UTC" with AD-13: `date` for calendar days, `timestamptz` UTC for instants.
- **Spine, Consistency conventions, Dates:** amend the same way, citing AD-13.
- **E01-REQ-11 (ticket):** "`SELECT` on schema `coa` and no other privilege" becomes "`USAGE` on schema `coa`, `SELECT` on its tables, and no other privilege" (AD-18).
- **Spine, Core entities diagram:** `FILE_VERSION` hangs off `FUNDING`, not `PROJECT`, because an Oscar file belongs to an activity. E04 reaches a project's file versions through its fundings.
- **Spine, Core entities:** placeholder names settled: `project`, `funding`, `person`, `organisation`, `participation`, `organisation_role`, `file_version`.
- **Spine, Contract index, row Target model:** canonical paths become `src/coa/target/` (records, vocab, tables, version) and `src/coa/target/migrations/`.

**Deferred:**

| Deferred | Owner | Revisit when |
|---|---|---|
| Calls for funding applications and call axes | Future minor version | Paris 1 call parsing is specified (mapping wiki §1.3) |
| Requested amount separate from granted amount | Future minor version | The graph model decides (mapping wiki open question) |
| Keywords beyond disciplines | E03, in `project.subjects` with scheme `keyword` | Paris 1 plugin |
| Which value CDB uses, Oscar or extracted description, and where that choice lives | E04 (inherited from the spine) | E04 design starts |
| Fingerprint canonical form and write order | E02 | E02 design |
| Per-story files, fixtures and CI workflow details | `bmad-build` | Each story |

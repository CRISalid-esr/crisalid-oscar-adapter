---
title: "crisalid-oscar-adapter — Architecture Spine"
template: arch-spine
label: "Architecture Spine"
version: 1.0.0
status: final
created: "2026-12-05"
updated: "2026-12-15"
sources:
  - docs/intent.md
  - _bmad-output/brief-crisalid-oscar-adapter/brief-crisalid-oscar-adapter.md
  - "Oscar source, Doctrine entities (local read-only checkout, branch p1ps-kusanagi, v2.15.0)"
---
# crisalid-oscar-adapter — Architecture Spine

## Table of Contents

- [Context and inherited invariants](#context-and-inherited-invariants)
- [Design paradigm and boundaries](#design-paradigm-and-boundaries)
- [AI and probabilistic boundaries](#ai-and-probabilistic-boundaries)
- [Invariants and decisions](#invariants-and-decisions)
- [Consistency conventions](#consistency-conventions)
- [Stack](#stack)
- [Structural seed and operations](#structural-seed-and-operations)
- [Contract index](#contract-index)
- [Capability map](#capability-map)
- [Explicitly deferred decisions](#explicitly-deferred-decisions)
- [Open questions](#open-questions)

## Context and inherited invariants

No PRD or parent `arch-enterprise` exists. The [product brief](../brief-crisalid-oscar-adapter/brief-crisalid-oscar-adapter.md) and the [intent](../../docs/intent.md) drive this spine. The repository holds no code yet, so there are no live conventions to ratify.

**Success measures (from the brief, no numeric bounds set):**

- First institution in the graph (SC-1).
- Configurable freshness (SC-2): the institution sets the refresh interval. The brief sets no global target.
- Nothing institution-specific in the common code (SC-3).
- Scientific descriptions filled (SC-4).

**Hard constraints (from the intent and `AGENTS.md`):**

- COA reads the Oscar database and never writes to it.
- COA changes nothing in Oscar, neither its code nor its database.
- CDB and CRISalid read only the intermediate database.
- The repository holds code only, never institution data.
- Private institution logic works without forking the common code.

**Oscar facts that bind the design** (read from Oscar 2.15.0 source):

- `dateupdated` is set by hand in about 18 places. The main activity edit does not set it, so `dateupdated` cannot drive change detection.
- Most deletes are hard SQL `DELETE`s: activities, projects, organisations, payments, dates, and person and organisation links. Only legacy paths set `status=0`.
- Attached files live in `contractdocument`, one row per version. `path` is relative to the Oscar config key `paths.document_oscar`.
- Oscar exposes no change feed, and its JSON exports need an interactive session.

## Design paradigm and boundaries

COA is a **modular monolith**: one Python package, `coa`, run as batch commands. Each command reads, transforms, compares and writes, then exits. There is no service, API or message queue.

| Module | Owns | May import |
|---|---|---|
| `coa.cli` | Typer commands, exit codes, run locks, run table rows | all `coa.*` |
| `coa.oscar` | Read-only SQLAlchemy model of the Oscar tables, Oscar session, file access (AD-7, AD-8) | nothing else in COA |
| `coa.target` | Target model: SQLAlchemy tables, Pydantic record types, Alembic migrations, `coa_meta`, internal tables (AD-1, AD-10) | nothing else in COA |
| `coa.plugins` | Transformation interface, entry-point loader (AD-2, AD-8) | `coa.oscar`, `coa.target` |
| `coa.sync` | Fingerprints, snapshot comparison, soft deletes, writes of Oscar-derived columns (AD-3, AD-4, AD-9) | `coa.target`, `coa.plugins` |
| `coa.extraction` | Extraction configuration, ILaaS client, extraction work state, intermediate files, writes of extraction columns (AD-6) | `coa.target`, `coa.oscar` (file access only) |
| Plugin package `coa_<institution>` | One institution's scope rules and mapping | `coa.oscar`, `coa.target` records, `coa.plugins` interface only |

```mermaid
flowchart TD
  CLI[coa.cli] --> SYNC[coa.sync]
  CLI --> EXT[coa.extraction]
  SYNC --> PLUG[coa.plugins]
  PLUG --> OSC[coa.oscar]
  PLUG --> TGT[coa.target]
  SYNC --> TGT
  EXT --> TGT
  EXT -->|file access| OSC
  INST[coa_paris1 / private plugin] -. entry point .-> PLUG
  INST --> OSC
  INST --> TGT
  OSC -->|SELECT, read-only| ODB[(Oscar DB)]
  TGT --> IDB[(Intermediate DB)]
  IDB --> CDB[CDB DAG]
```

**Data ownership:**

- Oscar owns the source data.
- The plugin owns the meaning: scope, typology mapping, and what a target project is.
- `coa.sync` alone writes Oscar-derived columns and file version records.
- `coa extract generate` alone writes intermediate files and the extraction work state.
- `coa extract import` alone writes extraction columns.
- `coa.cli` alone writes the run table.
- CDB only reads.

**Auth, tenancy and audit:**

- There are no end users. Each institution runs its own instance against its own databases, so there is no tenancy inside COA.
- Credentials come from configuration (AD-7).
- Each command run writes one row to a run table: command, start, end, status, and created, updated and deleted counts. For `coa extract generate`, the row also counts files processed, intermediate files written and results `rejected`. For `coa extract import`, the row counts intermediate files imported. This row is the audit trail and the measure of freshness (SC-2) and extraction coverage (SC-4).

**Telemetry:**

- Structured JSON logs with a run id.
- A non-zero exit code on failure, so the institution's scheduler can alert.

## AI and probabilistic boundaries

AD-6 holds the binding rules: two separate steps, intermediate files, its own columns, the reprocessing key. This section adds the guards around the LLM call.

- **Validation.** COA validates each ILaaS response against a Pydantic schema before storing it. IF a response fails validation, THEN `coa extract generate` records the pair as `rejected` with the reason in its work state and writes no intermediate file for the pair. COA retries a rejected pair only under a new configuration version.
- **Configuration.** The ILaaS base URL, API key, model name and prompt template path come from configuration. Code holds no model id. COA calls ILaaS through the OpenAI-compatible API.
- **Circuit breakers.** `COA_EXTRACT_MAX_FILES_PER_RUN` caps each `coa extract generate` run, and each call has a timeout. IF ILaaS is unreachable, THEN `coa extract generate` stops and exits non-zero. A refresh never waits on ILaaS.
- **Human review.** A human reviews the intermediate files before `coa extract import` runs. Human review is the only quality check on extracted values.
- **Confidentiality.** The institution runs ILaaS, so COA adds no confidentiality controls (brief).

## Invariants and decisions

### AD-1 — COA owns the target model as PostgreSQL tables [ADOPTED]
- **Binds:** all
- **Prevents:** CDB coupling to Oscar or to one institution's conventions; drifting copies of the schema.
- **Rule:** COA defines the target model as PostgreSQL tables in the intermediate database. COA owns the schema and its migrations. CDB reads these tables directly and reads nothing else.

### AD-2 — Institution logic is an entry-point plugin [ADOPTED]
- **Binds:** all
- **Prevents:** forks for private logic; institution conventions leaking into the common code (SC-3).
- **Rule:** An institution's transformation is a Python package that implements the COA transformation interface. The package registers under the `coa.institutions` entry-point group. Configuration selects one plugin by name. Each plugin's import name is `coa_<institution>`. Paris 1 ships in this repository as `coa_paris1`, in `institutions/paris1/`. A private plugin installs beside `crisalid-oscar-adapter`.

### AD-3 — Change detection compares fingerprinted snapshots
- **Binds:** all
- **Prevents:** missed edits and deletions. Oscar's `dateupdated` is unreliable and most deletes are hard deletes.
- **Rule:** Each refresh reads the institution's full Oscar scope and transforms it into target records. COA fingerprints each target record with a content hash and compares it with the stored fingerprint. A new key is a creation, a changed fingerprint is an update, and a missing key is a deletion. Fingerprints exclude extraction columns (AD-6). COA compares only rows of the run's own `source_system`.
- **Guard:** IF the deletions of one refresh exceed `COA_MAX_DELETE_RATIO` of the stored live rows, THEN `coa refresh` fails without writing. The default ratio is 0.2.
- **Why:** COA may not add triggers or replication to Oscar. Fingerprinting after the transformation also turns changes to the institution logic into updates.

### AD-4 — Deletions are soft in the target model [ADOPTED]
- **Binds:** all
- **Prevents:** CDB missing deletions.
- **Rule:** COA never removes a row from the target tables. When a record leaves the snapshot, COA sets its `deleted_at`. When the record comes back, COA clears `deleted_at`. CDB treats rows with `deleted_at` set as deleted.
- **Rule:** `coa refresh` sets `updated_at` when it writes a new fingerprint, a deletion or a restoration. `coa extract import` sets `updated_at` when it changes an extraction column (AD-6). No command sets `updated_at` on an unchanged row.

### AD-5 — One-shot Typer CLI commands, scheduled by the institution [ADOPTED]
- **Binds:** all
- **Prevents:** COA embedding a scheduler; overlapping runs.
- **Rule:** COA exposes Typer commands, among them `coa refresh`, `coa extract generate` and `coa extract import`, that run once and exit. The institution schedules them with cron or a systemd timer on the Oscar VM. Each command takes its own PostgreSQL advisory lock in the intermediate database. Different commands may run at the same time. A second concurrent run of the same command logs the skip and exits with code 0.

### AD-6 — LLM extraction runs in two separate steps with human review between them [ADOPTED]
- **Binds:** all
- **Prevents:** a slow or failing ILaaS call blocking a refresh; unreviewed LLM output reaching the target; refresh and extraction overwriting each other; reprocessing unchanged files (brief OQ-7).
- **Rule:** LLM extraction never runs inside `coa refresh`. Extraction has two steps, each its own command.
- **Rule:** Step 1, `coa extract generate`, calls ILaaS and writes intermediate files to the directory `COA_EXTRACT_OUTPUT_DIR`. Step 1 writes nothing to the target tables. The institution schedules step 1, for example once a night.
- **Rule:** Each intermediate file holds what a human needs to review one result: the project name, the extracted description and the documents used.
- **Rule:** Step 2, `coa extract import`, reads the intermediate files and writes their data to the target tables. A human reviews the intermediate files before step 2 runs.
- **Rule:** In v1, extraction produces one field: the project description.
- **Rule:** Each extracted field has its own columns in the target table, beside the Oscar-derived column. `coa extract import` alone writes them: the extracted value, source file version, model name, prompt version and extraction time.
- **Rule:** `coa refresh` never writes extraction columns. Refresh fingerprints exclude them.
- **Rule:** COA exposes both values. COA does not choose between the Oscar value and the extracted value.
- **Rule:** The plugin returns each attached file version in scope as a file version record, which `coa.sync` writes. One file version is one `contractdocument` row, keyed by `oscar:contractdocument:<id>`. The record carries the Oscar document type (`typedocument` id and label).
- **Rule:** The setting `COA_EXTRACT_DOCUMENT_TYPES` lists the `typedocument` ids that `coa extract generate` reads. `coa extract generate` ignores file versions of other types. Each institution sets its own list. Paris 1 uses type 25, "Dossier déposé".
- **Rule:** IF a file version is a zip archive, THEN `coa extract generate` unpacks it into a temporary directory outside the Oscar directory. `coa extract generate` deletes that directory when the file version is done, on success and on failure. `COA_EXTRACT_MAX_UNZIPPED_BYTES` caps the unpacked size, and COA rejects archive entries whose paths leave the temporary directory.
- **Rule:** `coa.extraction` turns documents into raw text through a `TextExtractor` interface. The default implementation uses Kreuzberg, for PDFs with a text layer, DOCX and XLSX. OCR stays off in v1, so COA needs no Tesseract on the Oscar VM.
- **Rule:** `coa extract generate` processes each pair of file version and extraction configuration version once. A new file version or a new configuration version creates new work. `coa extract generate` skips soft-deleted records.
- **Rule:** WHEN `coa extract import` changes an extraction column, it sets the row's `updated_at`.
- **Rule:** The extraction prompt is a template file, not code. COA ships a default template. An institution replaces it through the setting `COA_EXTRACT_PROMPT_TEMPLATE`, a file path, to state what to extract and what to leave out.
- **Rule:** The prompt version is the SHA-256 of the template file content. The prompt version is part of the extraction configuration version, so a changed template creates new work.

### AD-7 — Oscar access is read-only by construction
- **Binds:** all
- **Prevents:** any write to the Oscar database.
- **Rule:** COA connects to Oscar with a database role that has only `SELECT` rights. COA opens every Oscar transaction as `READ ONLY`. COA opens attached files in read mode only and never writes under the Oscar directory. COA runs as the Oscar user, so the filesystem does not enforce this rule; code review and tests do.

### AD-8 — Plugin contract: typed Oscar read model in, target records out [ADOPTED]
- **Binds:** all
- **Prevents:** plugins that write SQL against Oscar; common code that knows institution scope rules.
- **Rule:** The common code provides read-only SQLAlchemy 2 mapped classes for the Oscar tables COA uses, and a session on them. The plugin queries this read model with its own scope rules. The plugin returns target records as Pydantic models. The common code alone fingerprints the records, compares them and writes them to the intermediate database.

### AD-9 — Stable record identity from source ids [ADOPTED]
- **Binds:** all
- **Prevents:** spurious delete-and-create pairs on each refresh; key collisions between sources.
- **Rule:** Every target record carries a `source_system` and a `source_key`. The plugin derives `source_key` deterministically from Oscar ids, for example `oscar:activity:1234`. `source_system` names the institution's source, for example `oscar-paris1`. The pair is unique in each target table.

### AD-10 — Target model versioned by semver and Alembic [ADOPTED]
- **Binds:** all
- **Prevents:** CDB reading a schema it does not understand.
- **Rule:** Alembic migrations in COA alone change the intermediate database schema. COA writes the target model's semantic version to a `coa_meta` table. Only a major version bump may carry a breaking change.
- **Rule:** The semver contract covers every table in the `coa` schema of the intermediate database: target tables, with their extraction columns, and `coa_meta`. Internal tables, such as the run table and the extraction work state, live in the `coa_internal` schema and are outside the contract.

## Consistency conventions

| Concern | Convention |
|---|---|
| Language and style | Python, type hints everywhere, `ruff` for lint and format, `mypy --strict` on `coa/` |
| Packaging | `uv`, `pyproject.toml`, `src/` layout. The package is `crisalid-oscar-adapter` and the import name is `coa` |
| Names | Target tables and columns in `snake_case`, singular table names. Pydantic record classes in `PascalCase` with the suffix `Record`, for example `ProjectRecord` |
| Record identity | `(source_system, source_key)` on every target row (AD-9). `source_key` follows the form `oscar:<entity>:<id>` |
| Dates | Calendar days as `date` and instants as `timestamptz` in UTC in the intermediate database (E01 AD-13). COA reads Oscar's `timestamp` without time zone in the zone `COA_OSCAR_TIMEZONE`, default `Europe/Paris` |
| Bookkeeping columns | Every target table has `created_at`, `updated_at`, `deleted_at` (AD-4) and `fingerprint` |
| Fingerprint | SHA-256 of the record's canonical JSON form: sorted keys, bookkeeping fields excluded |
| Configuration | `pydantic-settings`, environment variables with the prefix `COA_`, optional `.env` file. Secrets never go in the repository |
| Logging | `structlog` JSON to stdout, with `run_id` on every line. Logs never contain document content |
| Errors | `coa refresh` transforms the full scope before its first write. IF the plugin fails on one record, THEN COA logs the error and fails the run before any write |
| Transactions | `coa refresh` writes each project with its dependent records in one transaction. `coa refresh` applies deletions only after every project write succeeds. IF a write fails, THEN committed projects stay, COA applies no deletions, and the next refresh completes the work |
| Tests | `pytest`. The intermediate database runs in `testcontainers` PostgreSQL. The Oscar read model runs against `tests/fixtures/oscar_schema.sql`, which holds only the tables and columns that `coa.oscar` maps, taken from the Doctrine entities |
| Commits and branches | Per `AGENTS.md`: one branch per story, `story-<epic>-<story>-<slug>` |

## Stack

Versions were checked on PyPI and endoflife.date on 2026-12-06. Pin compatible ranges (`~=`) in `pyproject.toml` and lock exact versions with `uv.lock`.

| Name | Version |
|---|---|
| Python | 3.14, current stable, supported until 2030-10 |
| PostgreSQL, intermediate database | 18 for development and CI. Supported from 16 |
| SQLAlchemy | 2.1.10 |
| psycopg (v3) | 3.3.9 |
| Alembic | 1.20.1 |
| Pydantic | 2.14.4 |
| pydantic-settings | 2.16.4 |
| Typer | 0.29.3 |
| openai (OpenAI-compatible client for ILaaS) | 3.65.0 |
| Kreuzberg (raw text extraction) | 4.10.4. Its abi3 wheel needs glibc 2.28 or later on the Oscar VM |
| structlog | 26.1.0 |
| pytest | 9.2.0 |
| testcontainers | 4.15.0 |
| ruff | 0.17.6 |
| mypy | 2.4.1 |
| uv | 0.13.13 or later |

The Oscar database is whatever PostgreSQL version the institution runs. COA only sends it portable `SELECT` statements.

## Structural seed and operations

**Deployment:**

- COA does not run in a container. Each institution clones the repository on the Oscar VM, beside the Oscar main directory, and runs COA as the same user as Oscar.
- `uv` installs the pinned Python version and the dependencies into the clone's virtual environment. The institution installs its plugin into the same environment.
- The institution schedules `coa refresh` and `coa extract generate` with that user's cron or a systemd timer, and runs `coa extract import` after review (AD-5, AD-6).
- COA needs three things:
  - a `SELECT`-only Oscar role;
  - read access to Oscar's document directory, `paths.document_oscar`;
  - an owner role on the intermediate database.
- The intermediate database needs its own read-only role for CDB.

**Environments:**

- Development and CI use docker compose with PostgreSQL 18 and a fixture Oscar schema.
- Institutions run production on their Oscar VM.

**Operational envelope:**

- **Refresh interval:** set by the institution (SC-2). The shortest supported interval is twice the measured duration of a full Paris 1 refresh. E03 measures it.
- **Backups:** the intermediate database can be rebuilt from Oscar with one full refresh, apart from extraction columns and the extraction work state. Institutions back up the intermediate database, because rebuilding extracted values costs LLM calls.
- **Cost:** the only metered dependency is ILaaS, which `COA_EXTRACT_MAX_FILES_PER_RUN` caps.
- **Pre-ship gates:**
  - CI runs lint, type checks and tests.
  - A stub second institution plugin runs in CI, to show the common code holds no institution logic (SC-3).

**Directory scaffold:**

```
src/coa/{cli,oscar,target,plugins,sync,extraction}/
src/coa/target/migrations/        # Alembic
institutions/paris1/              # package coa_paris1, own pyproject, entry point coa.institutions
tests/{unit,integration}/
tests/fixtures/oscar_schema.sql
docker/compose.dev.yaml
```

**Core entities** (table names settled by the [E01 tech design](../initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md)):

```mermaid
erDiagram
  PROJECT ||--o{ PARTICIPATION : has
  PERSON ||--o{ PARTICIPATION : plays
  PROJECT ||--o{ ORGANISATION_ROLE : has
  ORGANISATION ||--o{ ORGANISATION_ROLE : plays
  PROJECT ||--o{ FUNDING : receives
  FUNDING ||--o{ FILE_VERSION : attaches
  FILE_VERSION ||--o{ EXTRACTION_ATTEMPT : "processed in (internal)"
```

The project description's extraction columns sit on PROJECT. A project reaches its file versions through its fundings. The tables are `project`, `funding`, `person`, `organisation`, `participation`, `organisation_role` and `file_version`.

## Contract index

| Contract | Status | Owning epic | Canonical path |
|---|---|---|---|
| Target model: intermediate database schema and semver | Planned | E01 | `src/coa/target/` (`records.py`, `vocab.py`, `tables.py`, `version.py`) and `src/coa/target/migrations/`. Design: [E01 tech design](../initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md) |
| Oscar read model: mapped classes for plugins | Planned | E02 | `src/coa/oscar/`. Design: [E02 tech design](../initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md) |
| Plugin transformation interface and entry point `coa.institutions` | Planned | E02 | `src/coa/plugins/`. Design: [E02 tech design](../initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md) |
| Extraction configuration: field, document type ids, prompt template and its variables, configuration version | Planned | E04 | `src/coa/extraction/` |

## Capability map

| Epic | Capability | Location | Governing decisions |
|---|---|---|---|
| E01 — Target model | Intermediate database schema, migrations, `coa_meta`, model aligned with the graph, with the CDB maintainers | `coa.target` | AD-1, AD-4, AD-9, AD-10 |
| E02 — Oscar reading and refresh | Read-only Oscar model, plugin interface and entry-point loader, Typer CLI, snapshot comparison, soft deletes, run locks, run table, a test-only stub plugin | `coa.oscar`, `coa.plugins`, `coa.sync`, `coa.cli` | AD-2, AD-3, AD-4, AD-5, AD-7, AD-8 |
| E03 — Paris 1 and proof of no institution logic | Paris 1 plugin, stub second institution run in CI (SC-3) | `institutions/paris1` | AD-2, AD-8, AD-9 |
| E04 — LLM extraction | `coa extract generate` and `coa extract import` for the project description, document type filter, zip unpacking, raw text extraction, intermediate files for human review, extraction configuration, default prompt template, `TextExtractor` with Kreuzberg, ILaaS client, extraction columns, work state | `coa.extraction` | AD-6 |

## Explicitly deferred decisions

| Deferred | Owner | Revisit when |
|---|---|---|
| Which Oscar tables the read model maps beyond the core set | E02, extended by E03 and E04 | The Paris 1 plugin needs a table |
| Which value CDB uses, Oscar or extracted description, and where that choice lives (CDB rule or a database view in the contract) | E04 | E04 design starts |
| Extraction configuration format, template engine, the variables a prompt template receives, and the intermediate file format | E04 | E04 design starts |
| Fields beyond the project description (brief OQ-5) | Institution IT developer, in E04 | After v1 |

## Open questions

- ILaaS quotas or spending limits that bound `COA_EXTRACT_MAX_FILES_PER_RUN`. The institution running ILaaS can answer; E04 needs it.
- Paris 1 refresh duration, which sets the shortest refresh interval. E03 measures it on the first full Paris 1 refresh. The data volume is answered in order of magnitude in the [E02 tech design](../initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md).

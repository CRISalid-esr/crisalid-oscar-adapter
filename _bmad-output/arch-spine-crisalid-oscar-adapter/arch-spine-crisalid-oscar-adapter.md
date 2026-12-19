---
title: "crisalid-oscar-adapter — Architecture Spine"
template: arch-spine
label: "Architecture Spine"
version: 1.1.0
status: final
created: "2026-12-05"
updated: "2026-12-16"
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
| `coa.extraction` | Extraction configuration, ILaaS client, extraction work state, record files, writes of extraction columns (AD-6) | `coa.target`, `coa.oscar` (file access only) |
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
- `coa extract generate` alone writes record files, the extraction work state and extraction columns.
- `coa.cli` alone writes the run table.
- CDB only reads.

**Auth, tenancy and audit:**

- There are no end users. Each institution runs its own instance against its own databases, so there is no tenancy inside COA.
- Credentials come from configuration (AD-7).
- Each command run writes one row to a run table: command, start, end, status, and created, updated and deleted counts. For `coa extract generate`, the row counts files processed, projects written, projects `rejected`, projects without text and projects still pending. This row is the audit trail and the measure of freshness (SC-2) and extraction coverage (SC-4).

**Telemetry:**

- Structured JSON logs with a run id.
- A non-zero exit code on failure, so the institution's scheduler can alert.

## AI and probabilistic boundaries

AD-6 holds the binding rules: one command outside refresh, three typed variants per language, the work key, the record file. This section adds the guards around the LLM call. The [E04 tech design](../initiative-crisalid-oscar-adapter/tickets/epic-llm-extraction/arch-epic-llm-extraction/arch-epic-llm-extraction.md) holds the details.

- **Validation.** COA validates each ILaaS response against a Pydantic schema before it writes. IF a response fails validation, THEN `coa extract generate` records the project as `rejected` with the reason and changes no extraction column. COA processes a rejected project again under a new work key, or when the institution runs `coa extract generate --retry-rejected`.
- **No human review.** `coa extract generate` writes validated values directly. Each column names the kind of its value (public, internal, generated), so readers judge a value by its kind. COA does not check that copied values appear word for word in the documents.
- **Configuration.** The ILaaS base URL, API key, model name and prompt template path come from configuration. Code holds no model id. COA calls ILaaS through `langchain-openai` `ChatOpenAI`, as CRISalid agents do.
- **Circuit breakers.** `COA_EXTRACT_MAX_PROJECTS_PER_RUN` caps the projects of one run, and `COA_EXTRACT_MAX_INPUT_CHARS` caps the text of one call. Each call has a timeout. IF ILaaS is unreachable, THEN `coa extract generate` stops and exits non-zero. A refresh never waits on ILaaS.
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
- **Rule:** `coa refresh` sets `updated_at` when it writes a new fingerprint, a deletion or a restoration. `coa extract generate` sets `updated_at` when it changes an extraction column (AD-6). No command sets `updated_at` on an unchanged row.

### AD-5 — One-shot Typer CLI commands, scheduled by the institution [ADOPTED]
- **Binds:** all
- **Prevents:** COA embedding a scheduler; overlapping runs.
- **Rule:** COA exposes Typer commands, among them `coa refresh` and `coa extract generate`, that run once and exit. The institution schedules them with cron or a systemd timer on the Oscar VM. Each command takes its own PostgreSQL advisory lock in the intermediate database. Different commands may run at the same time. A second concurrent run of the same command logs the skip and exits with code 0.

### AD-6 — LLM extraction runs in its own command and writes typed columns without review [ADOPTED]
- **Binds:** all
- **Prevents:** a slow or failing ILaaS call blocking a refresh; refresh and extraction overwriting each other; reprocessing unchanged projects (brief OQ-7); mixing extracted and copied text without saying which is which.
- **Rule:** LLM extraction never runs inside `coa refresh`. One command, `coa extract generate`, calls ILaaS and writes the results. The institution schedules it, for example once a night.
- **Rule:** No human reviews the results before they reach the target tables. COA has no import command.
- **Rule:** In v1, extraction produces one field, the project description, in three variants: `public_description` and `internal_description`, copied from the documents, and `generated_description`, a summary the LLM writes.
- **Rule:** Each variant holds one value per language, for any language. A new language needs no schema change. `generated_description` uses the languages of a setting, `fr` and `en` by default.
- **Rule:** One extraction reads all of a project's in-scope file versions together, in one ILaaS call.
- **Rule:** The extraction columns sit on `project`, beside the Oscar `description`. `coa extract generate` alone writes them: the three variants, the source file versions, model name, prompt version and extraction time.
- **Rule:** For each project it processes, `coa extract generate` writes a record file to `COA_EXTRACT_OUTPUT_DIR`: the project name, the LLM output and the documents used. Record files are a trace; no command reads them.
- **Rule:** `coa refresh` never writes extraction columns. Refresh fingerprints exclude them.
- **Rule:** COA exposes all values. COA does not choose between the Oscar value and the extracted values.
- **Rule:** The plugin returns each attached file version in scope as a file version record, which `coa.sync` writes. One file version is one `contractdocument` row, keyed by `oscar:contractdocument:<id>`. The record carries the Oscar document type (`typedocument` id and label).
- **Rule:** The setting `COA_EXTRACT_DOCUMENT_TYPES` lists the `typedocument` ids that `coa extract generate` reads. `coa extract generate` ignores file versions of other types. Each institution sets its own list. Paris 1 uses type 25, "Dossier déposé".
- **Rule:** IF a file version is a zip archive, THEN `coa extract generate` unpacks it into a temporary directory outside the Oscar directory. `coa extract generate` deletes that directory when the project is done, on success and on failure. `COA_EXTRACT_MAX_UNZIPPED_BYTES` caps the unpacked size, and COA rejects archive entries whose paths leave the temporary directory.
- **Rule:** `coa.extraction` turns documents into raw text through a `TextExtractor` interface. The default implementation uses Kreuzberg, for PDFs with a text layer, DOCX and XLSX. OCR stays off in v1, so COA needs no Tesseract on the Oscar VM.
- **Rule:** `coa extract generate` processes each pair of a project's in-scope file version set and extraction configuration version once. A new file version or a new configuration version creates new work. `coa extract generate` skips soft-deleted records.
- **Rule:** WHEN `coa extract generate` changes an extraction column, it sets the row's `updated_at`.
- **Rule:** The extraction prompt is a template file, not code. COA ships a default template. An institution replaces it through the setting `COA_EXTRACT_PROMPT_TEMPLATE`, a file path, to state what to extract, what to leave out and what marks a passage as public.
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
- **Rule:** Alembic migrations in COA alone change the intermediate database schema. COA writes the target model's semantic version to a `coa_meta` table. From 1.0.0, only a major version bump may carry a breaking change; below 1.0.0, a minor bump carries it (E05 AD-52).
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
| langchain-openai (OpenAI-compatible client for ILaaS, as in CRISalid agents) | 1.8.10, checked 2026-12-16 |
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
- The institution schedules `coa refresh` and `coa extract generate` with that user's cron or a systemd timer (AD-5, AD-6).
- COA needs three things:
  - a `SELECT`-only Oscar role;
  - read access to Oscar's document directory, `paths.document_oscar`;
  - an owner role on the intermediate database.
- The intermediate database needs its own read-only role for CDB.

**Environments:**

- Development and CI use docker compose with PostgreSQL 18 and a fixture Oscar schema.
- Institutions run production on their Oscar VM.

**Operational envelope:**

- **Refresh interval:** set by the institution (SC-2). The shortest supported interval is 30 seconds: twice the 14.4-second first full Paris 1 refresh, measured against a local copy of Paris 1's Oscar (2026-12-15).
- **Backups:** the intermediate database can be rebuilt from Oscar with one full refresh, apart from extraction columns and the extraction work state. Institutions back up the intermediate database, because rebuilding extracted values costs LLM calls. Record files are a trace only; losing them loses no target data.
- **Cost:** the only metered dependency is ILaaS. `COA_EXTRACT_MAX_PROJECTS_PER_RUN` times `COA_EXTRACT_MAX_INPUT_CHARS` bounds the input of one run.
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
  PROJECT ||--o{ EXTRACTION_ATTEMPT : "processed in (internal)"
```

The project description's extraction columns sit on PROJECT. A project reaches its file versions through its fundings. Extraction work state is kept per project and file version set. The tables are `project`, `funding`, `person`, `organisation`, `participation`, `organisation_role` and `file_version`.

## Contract index

| Contract | Status | Owning epic | Canonical path |
|---|---|---|---|
| Target model: intermediate database schema and semver | Built | E01 | `src/coa/target/` (`records.py`, `vocab.py`, `tables.py`, `version.py`) and `src/coa/target/migrations/`. Design: [E01 tech design](../initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md). E04 adds the extraction columns on `project` (model 0.2.0) |
| Oscar read model: mapped classes for plugins | Built | E02 | `src/coa/oscar/`. Design: [E02 tech design](../initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md) |
| Plugin transformation interface and entry point `coa.institutions` | Built | E02 | `src/coa/plugins/`. Design: [E02 tech design](../initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md) |
| Extraction configuration: settings, document type ids, generated languages, prompt template and its variables, configuration version and work key | Designed | E04 | `src/coa/extraction/`. Design: [E04 tech design](../initiative-crisalid-oscar-adapter/tickets/epic-llm-extraction/arch-epic-llm-extraction/arch-epic-llm-extraction.md) |

## Capability map

| Epic | Capability | Location | Governing decisions |
|---|---|---|---|
| E01 — Target model | Intermediate database schema, migrations, `coa_meta`, model aligned with the graph, with the CDB maintainers | `coa.target` | AD-1, AD-4, AD-9, AD-10 |
| E02 — Oscar reading and refresh | Read-only Oscar model, plugin interface and entry-point loader, Typer CLI, snapshot comparison, soft deletes, run locks, run table, a test-only stub plugin | `coa.oscar`, `coa.plugins`, `coa.sync`, `coa.cli` | AD-2, AD-3, AD-4, AD-5, AD-7, AD-8 |
| E03 — Paris 1 and proof of no institution logic | Paris 1 plugin, stub second institution run in CI (SC-3) | `institutions/paris1` | AD-2, AD-8, AD-9 |
| E04 — LLM extraction | `coa extract generate` for the project description in three variants per language, document type filter, zip unpacking, raw text extraction, record files, extraction configuration, default prompt template, `TextExtractor` with Kreuzberg, ILaaS client, extraction columns, work state | `coa.extraction` | AD-6 |

## Explicitly deferred decisions

| Deferred | Owner | Revisit when |
|---|---|---|
| Which Oscar tables the read model maps beyond the core set | E02, extended by E03 and E04 | The Paris 1 plugin needs a table |
| Fields beyond the project description (brief OQ-5) | Institution IT developer, in a later epic | After v1 |

## Open questions

- ILaaS quotas or spending limits that bound `COA_EXTRACT_MAX_PROJECTS_PER_RUN` and `COA_EXTRACT_MAX_INPUT_CHARS`. The institution running ILaaS can answer before the first production run.

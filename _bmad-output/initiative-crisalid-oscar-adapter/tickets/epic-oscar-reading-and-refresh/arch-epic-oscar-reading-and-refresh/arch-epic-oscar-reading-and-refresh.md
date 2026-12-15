---
title: "Oscar reading and refresh — Epic Technical Design"
template: arch-epic
label: "Epic Technical Design"
version: 1.3.1
status: final
created: "2026-12-15"
updated: "2026-12-15"
view: offer
sources:
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/epic-oscar-reading-and-refresh.md
  - _bmad-output/initiative-crisalid-oscar-adapter/initiative-crisalid-oscar-adapter.md
  - _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md
  - "Live code: src/coa/target, tests/, pyproject.toml, .github/workflows/ci.yml"
  - "Oscar source, Doctrine entities (local read-only checkout, branch p1ps-kusanagi)"
---

# Oscar reading and refresh — Epic Technical Design

## Table of Contents

- [Context and inherited spine](#context-and-inherited-spine): epic, OKRs, invariants, binding decisions
- [Codebase grounding](#codebase-grounding): E01 code, test patterns, Oscar facts, volume
- [Story seam contracts](#story-seam-contracts): module layout, plugin interface, read model, fingerprint, settings, CLI
- [Data schema and migrations](#data-schema-and-migrations): run table, migration 0004
- [Component and state flows](#component-and-state-flows): refresh sequence, write phases, run states
- [Invariants and decisions](#invariants-and-decisions): AD-19 to AD-27
- [Stack](#stack): Typer and structlog added
- [Spine impact and deferred](#spine-impact-and-deferred): amendments, E03 hand-offs, deferred work
- [Open questions](#open-questions)

## Context and inherited spine

- **Epic:** [Oscar reading and refresh](../epic-oscar-reading-and-refresh.md), requirements E02-REQ-01 to E02-REQ-26.
- **Parent:** [initiative](../../../initiative-crisalid-oscar-adapter.md), capability E02.
- **Spine:** [architecture spine](../../../../arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md).
- **Sibling:** [E01 tech design](../../epic-target-model/arch-epic-target-model/arch-epic-target-model.md), which holds AD-11 to AD-18.
- **OKRs:** configurable freshness (SC-2) and nothing institution-specific in the common code (SC-3). Both are binary. No numeric bounds are set.
- **Invariants:** Oscar read only (INV-1), Oscar unchanged (INV-2), generic common code (INV-5), private logic without fork (INV-6), soft deletes (INV-7), stable identity (INV-8), refresh never waits on the LLM (INV-10).

**Binding decisions:**

| Decision | What it fixes here |
|---|---|
| Entry-point plugin (AD-2) | Group `coa.institutions`, one plugin chosen by name, import name `coa_<institution>` |
| Fingerprinted snapshots (AD-3) | Full scope each run, SHA-256 per record, compare within `source_system`, delete guard |
| Soft deletes (AD-4) | `deleted_at` set and cleared, `updated_at` only on a real change |
| One-shot Typer commands (AD-5) | Advisory lock per command, skip exits 0 |
| Read-only Oscar access (AD-7) | `SELECT`-only role, `READ ONLY` transactions, files in read mode |
| Plugin contract (AD-8) | SQLAlchemy 2 read model in, Pydantic records out, common code alone writes |
| References by source key (AD-12) | Deferrable composite foreign keys. Persons and organisations written no later than their referrers |
| Dates (AD-13) | Oscar `timestamp` read in `COA_OSCAR_TIMEZONE` |
| Records carry business data only (AD-16) | `coa.sync` adds `source_system` and `fingerprint` |
| One Alembic history (AD-17) | The run table is a new revision on the single head |

## Codebase grounding
**This repository (E01 build):**

- `coa.target` exists: `records.py` (seven frozen `<Entity>Record` models, `extra="forbid"`), `vocab.py`, `tables.py` (`TARGET_TABLES` in dependency order, schemas `COA` and `COA_INTERNAL`), `version.py`, `settings.py` and migrations `0001` to `0003`.
- `TargetSettings` holds `target_database_url` and `cdb_role` only. `COA_SOURCE_SYSTEM`, named by E01 AD-16, is not in code yet. E02 adds it.
- `coa.cli`, `coa.oscar`, `coa.plugins` and `coa.sync` do not exist. `typer` and `structlog` are not dependencies yet.
- The Alembic environment reads a `TargetSettings` from `config.attributes["settings"]` and limits autogenerate to schemas `coa` and `coa_internal`.
- **Test pattern:** one `testcontainers` PostgreSQL per session, a fresh database per test owned by a non-superuser `coa_owner`, a `coa_cdb` role, synthetic passwords (`tests/conftest.py`). CI runs ruff, mypy and pytest on PostgreSQL 16 and 18.

**Oscar facts that bind the read model** (Doctrine entities, Oscar 2.15):

- Doctrine's default naming gives the table names: lowercase class name (`activityperson`, `contractdocument`). `Role` maps to `user_role`.
- Most entities use `TraitTrackable`: `id`, `status`, `datecreated`, `dateupdated`, `datedeleted`, and `createdby`/`updatedby`/`deletedby` references. The legacy soft delete is `status = 0`. The plugin decides what `status` means for scope.
- `project` and `activity` each have their own many-to-many link to `discipline`: `project_discipline` and `activity_discipline`.
- `activity.numbers` is a Doctrine `object` column: serialized PHP in a `text` column.
- `activity.project_id` accepts null. Activities without a project exist in practice.
- `contractdocument.location` defaults to `local` and can hold a URL instead of a file path.

**Volume** (local Oscar copy, counted read-only on 2026-12-15): tens of thousands of rows across the core tables, and some hundreds of file versions. A full in-memory snapshot fits easily. The shortest refresh interval stays to measure on a full Paris 1 refresh (E03).


## Story seam contracts
**Module layout** (public names only; files are the build's choice):

| Module | Public surface |
|---|---|
| `coa.oscar` | `OscarBase` and the mapped classes, `OscarSettings`, `oscar_session()`, `open_document()` |
| `coa.plugins` | `TargetSnapshot`, `InstitutionPlugin`, `PluginFactory`, `load_plugin(name)`, `UnknownPluginError` |
| `coa.sync` | `canonical_form(record)`, `fingerprint(record)`, `plan_refresh()`, `apply_plan()`, `RefreshPlan`, `RefreshCounts`, `InvalidSnapshotError`, `DeleteGuardError`, `SyncSettings` |
| `coa.target` (E01, extended) | `TargetConnectionSettings`, table `run` in `tables.py`, outside `TARGET_TABLES` |
| `coa.cli` | Typer app `coa`, command `refresh`, run lock, run row, `structlog` setup |
| `coa_stub` (test-only package) | `create_plugin()`, registered as `stub` in `coa.institutions` |

**Plugin interface (AD-20):**

```python
@dataclass(frozen=True)
class TargetSnapshot:
    organisations: tuple[OrganisationRecord, ...] = ()
    persons: tuple[PersonRecord, ...] = ()
    projects: tuple[ProjectRecord, ...] = ()
    fundings: tuple[FundingRecord, ...] = ()
    participations: tuple[ParticipationRecord, ...] = ()
    organisation_roles: tuple[OrganisationRoleRecord, ...] = ()
    file_versions: tuple[FileVersionRecord, ...] = ()

class InstitutionPlugin(Protocol):
    def transform(self, session: Session) -> TargetSnapshot: ...

PluginFactory = Callable[[], InstitutionPlugin]
```

A plugin package registers its factory:

```toml
[project.entry-points."coa.institutions"]
stub = "coa_stub:create_plugin"
```

**Oscar read model (AD-23):**

- SQLAlchemy 2 declarative classes on `OscarBase`, one per mapped table. Each class maps only the columns some plugin uses. The fixture schema holds the same columns (E02-REQ-26).
- Relationships are `viewonly=True`.
- Core tables: `activity`, `project`, `person`, `organization`, `activityperson`, `projectmember`, `activityorganization`, `projectpartner`, `user_role`, `organizationrole`, `organizationtype`, `activitytype`, `contractdocument`, `typedocument`, `currency`, `workpackage`, `workpackageperson`, `discipline`, `activity_discipline`, `project_discipline`. E03 and E04 add columns and tables.
- `OscarTimestamp`, a `TypeDecorator` on `timestamp without time zone`, returns an aware `datetime` in `COA_OSCAR_TIMEZONE` (E02-REQ-03). Oscar `date` columns stay `datetime.date`.
- Serialized PHP columns such as `activity.numbers` map as `str`. The plugin decodes them.
- `oscar_session()` yields a `Session` in one `REPEATABLE READ READ ONLY` transaction that lasts the whole `transform` call (E02-REQ-02). The plugin never commits, rolls back or closes the session.

**File access (AD-26):** `open_document(source_path: str) -> BinaryIO` opens a file under `COA_OSCAR_DOCUMENT_ROOT` in mode `rb`. E04 is its only caller. E02 tests it.

**Fingerprint (AD-22):** `canonical_form(record)` returns the Python values that `coa.sync` writes. `fingerprint(record)` returns the lowercase hex SHA-256 of that form serialized as JSON.

**Sync contract:**

```python
@dataclass(frozen=True)
class TableCounts:
    created: int = 0
    updated: int = 0
    deleted: int = 0
    restored: int = 0

RefreshCounts = dict[str, TableCounts]  # key: target table name

def plan_refresh(snapshot: TargetSnapshot, conn: Connection, source_system: str,
                 max_delete_ratio: float) -> RefreshPlan: ...
def apply_plan(plan: RefreshPlan, engine: Engine,
               on_progress: Callable[[RefreshCounts], None]) -> RefreshCounts: ...
```

- `plan_refresh` reads the stored rows, runs the AD-21 checks and raises `InvalidSnapshotError` or `DeleteGuardError`. It writes nothing.
- `RefreshPlan` exposes `planned: RefreshCounts`. Its other fields are private to `coa.sync`.
- `apply_plan` calls `on_progress` with the applied counts after each committed transaction. `coa.cli` records the last applied counts on a failed run.

**Settings** (prefix `COA_`, one settings class per module, so `coa.oscar` imports nothing else from COA):

| Setting | Class | Default | Use |
|---|---|---|---|
| `COA_OSCAR_DATABASE_URL` | `OscarSettings` | required | `SELECT`-only Oscar role |
| `COA_OSCAR_TIMEZONE` | `OscarSettings` | `Europe/Paris` | Zone of Oscar `timestamp` values |
| `COA_OSCAR_DOCUMENT_ROOT` | `OscarSettings` | required by `open_document()` only | Oscar `paths.document_oscar` |
| `COA_INSTITUTION` | `RefreshSettings` (`coa.cli`) | required | Entry-point name of the plugin |
| `COA_SOURCE_SYSTEM` | `SyncSettings` | required | `source_system` on every row (E01 AD-16) |
| `COA_MAX_DELETE_RATIO` | `SyncSettings` | `0.2` | Delete guard, per table |
| `COA_TARGET_DATABASE_URL` | `TargetConnectionSettings` (new base of E01 `TargetSettings`) | required | Owner connection. `coa refresh` reads only this class, so it does not need `COA_CDB_ROLE` |

**CLI contract:**

| Exit code | Meaning |
|---|---|
| `0` | Refresh succeeded, or skipped because another `coa refresh` holds the lock |
| `1` | Refresh failed: plugin load or plugin error, target unreachable, invalid snapshot, delete guard, write error, unexpected error (`refresh failed`) |
| `2` | Configuration error: missing or invalid setting, unknown plugin. Settings and plugin lookup run before the lock, so exit 2 writes no run row |


## Data schema and migrations
E02 adds no column to schema `coa`. It adds one internal table, outside the contract (spine AD-10), so `TARGET_MODEL_VERSION` stays unchanged.

**`coa_internal.run`** (AD-24), declared as `run` in `coa.target.tables`, outside `TARGET_TABLES`:

| Column | Type | Notes |
|---|---|---|
| `id` | `uuid primary key` | The `run_id` of the logs |
| `command` | `text not null` | `refresh`. E04 adds `extract generate` and `extract import` |
| `institution` | `text null` | `COA_INSTITUTION` |
| `source_system` | `text null` | `COA_SOURCE_SYSTEM` |
| `started_at` | `timestamptz not null` | |
| `ended_at` | `timestamptz null` | Null while `running` |
| `status` | `text not null` | `CHECK` in `running`, `succeeded`, `failed`, `skipped`, `abandoned` |
| `created`, `updated`, `deleted`, `restored` | `integer null` | Totals over the seven tables. Null on `skipped` and on failures before planning |
| `counts` | `jsonb not null default '{}'` | Per-table detail, `{"project": {"created": 0, ...}}`. E04 adds its own keys |
| `error` | `text null` | Exception class and message. Never document content |

Index on `(command, started_at)`.

**Migration sequence:**

1. `0004_run_table`: create `coa_internal.run`. No `coa_meta` update (AD-17 applies to schema `coa` only). Downgrade drops the table.

**Tests that hold the schema:** the E01 autogenerate test covers the new table. The CDB role cannot read `coa_internal.run` (E01 AD-18).


## Component and state flows
**Refresh sequence:**

```mermaid
sequenceDiagram
  participant CLI as coa.cli
  participant IDB as Intermediate DB
  participant PL as plugin
  participant ODB as Oscar DB
  participant SY as coa.sync
  CLI->>CLI: read settings, load_plugin(COA_INSTITUTION)
  alt configuration error
    CLI-->>CLI: exit 2, no run row, no connection
  end
  CLI->>IDB: open lock connection
  alt target unreachable
    CLI-->>CLI: exit 1, Oscar not read
  end
  CLI->>IDB: pg_try_advisory_lock(refresh)
  alt lock held by another run
    CLI->>IDB: insert run row (skipped)
    CLI-->>CLI: exit 0
  end
  CLI->>IDB: mark older running refresh rows abandoned
  CLI->>IDB: insert run row (running)
  CLI->>PL: transform(read-only session)
  PL->>ODB: SELECT (READ ONLY)
  PL-->>CLI: TargetSnapshot
  CLI->>SY: plan_refresh(snapshot)
  SY->>IDB: read stored keys, fingerprints, deleted_at
  SY-->>CLI: plan, or invalid snapshot / delete guard
  CLI->>SY: apply_plan(plan)
  SY->>IDB: phase 1, phase 2 per tree, phase 3
  CLI->>IDB: run row succeeded with counts
  CLI->>IDB: release lock
```

Any failure before phase 1 writes nothing to schema `coa`. The run row becomes `failed` with `error`, and `coa refresh` exits non-zero.

**Write phases (AD-19):**

| Phase | Transaction | Contents | On failure |
|---|---|---|---|
| 1 | One | Creations, updates and restorations of `organisation` and `person` | Roll back. No phase 2 or 3. Exit 1 |
| 2 | One per project tree | The root project, its descendants, and their `funding`, `participation`, `organisation_role` and `file_version` rows | Roll back that tree. Commit no further tree. No phase 3. Exit 1 |
| 3 | One | All soft deletions, every table | Roll back. Exit 1 |

Trees commit in `source_key` order of their root, so reruns are reproducible. A tree with no change opens no transaction.

**Change classes per record (E02-REQ-12 to -15):**

```mermaid
stateDiagram-v2
  [*] --> Live: new key (created)
  Live --> Live: fingerprint changed (updated)
  Live --> Live: fingerprint same (no write)
  Live --> Deleted: key missing (deleted_at set)
  Deleted --> Live: key back (deleted_at cleared, restored)
  Deleted --> Deleted: key still missing (no write)
```

A restored record also takes its new fingerprint and values in the same write.

**Run status:**

```mermaid
stateDiagram-v2
  [*] --> skipped: lock held
  [*] --> running: lock taken
  running --> succeeded
  running --> failed
  running --> abandoned: process died, next run marks it
```


## Invariants and decisions
### AD-19 — The project tree is the write unit
- **Binds:** E02, E03
- **Prevents:** a work package committed before its parent project; a funding committed apart from its project; half-written trees.
- **Rule:** `coa.sync` writes in three phases: persons and organisations, then each project tree, then deletions.
- **Rule:** A project tree is one root project with every descendant through `parent_key`.
- **Rule:** The tree transaction also holds every `funding`, `participation`, `organisation_role` and `file_version` row whose project is in the tree.
- **Rule:** `coa.sync` finds the project of a `file_version` through its `funding_key`.
- **Rule:** `coa.sync` sets `updated_at` to the transaction time on each creation, update, restoration and soft deletion. `coa.sync` writes no other row (E02-REQ-15, AD-4).
- **Why:** The E01 rule that a row's funding belongs to the row's project or an ancestor keeps each tree closed. This satisfies E02-REQ-18 and E01 AD-12.

### AD-20 — Plugin factory returns a typed snapshot
- **Binds:** E02, E03, E04
- **Prevents:** plugins reading settings at import time; untyped record lists; plugin code inside `coa`.
- **Rule:** The `coa.institutions` entry point names a zero-argument factory that returns an `InstitutionPlugin`.
- **Rule:** `coa refresh` calls the factory once, then calls `transform` once with a read-only Oscar session.
- **Rule:** `transform` returns one `TargetSnapshot` with every in-scope record.
- **Rule:** A plugin reads its own settings with its own prefix, for example `COA_PARIS1_`.
- **Rule:** IF no entry point has the name `COA_INSTITUTION`, THEN `coa refresh` exits with code 2 and names the plugin (E02-REQ-07).

### AD-21 — The snapshot is checked before any write
- **Binds:** E02, E03
- **Prevents:** a plugin bug found halfway through phase 2; a mass deletion from an empty or partial scope.
- **Rule:** `coa.sync` rejects a snapshot with two records of one type and one `source_key` (E02-REQ-10).
- **Rule:** `coa.sync` rejects a snapshot with a `*_key` that names no record of the referenced type in the snapshot.
- **Rule:** `coa.sync` rejects a snapshot with a cycle in `project.parent_key` or `organisation.parent_key`.
- **Rule:** `coa.sync` rejects a snapshot with a `funding_key` whose funding is in another project tree than the row's project.
- **Rule:** For each table, `coa.sync` divides the planned deletions by the live rows of `COA_SOURCE_SYSTEM`.
- **Rule:** IF one ratio exceeds `COA_MAX_DELETE_RATIO`, THEN `coa refresh` fails before phase 1 and logs each table's ratio.
- **Rule:** `coa.sync` skips the guard for a table with no live rows.
- **Rule:** The guard has no floor of live rows. An operator who expects a mass deletion sets `COA_MAX_DELETE_RATIO=1` for one run.
- **Why:** A soft-deleted row returns only after a later refresh, so a wrong mass deletion costs one bad refresh window.

### AD-22 — Canonical form: sorted, UTC, compact JSON
- **Binds:** E02, E03
- **Prevents:** false updates from list order or time zone offsets; two fingerprint implementations.
- **Rule:** `canonical_form` starts from `record.model_dump(mode="python")`.
- **Rule:** `canonical_form` converts every `datetime` value to UTC.
- **Rule:** `canonical_form` sorts `identifiers` by `(type, value)`.
- **Rule:** `canonical_form` sorts `subjects` by `(scheme, code or "", label)`.
- **Rule:** `coa.sync` writes the `canonical_form` values to the target row.
- **Rule:** `fingerprint` serializes the `canonical_form` with `json.dumps`: `sort_keys=True`, separators `(",", ":")`, `ensure_ascii=False`, UTF-8.
- **Rule:** `fingerprint` writes dates and datetimes in ISO 8601, and a `Decimal` as `str(value)`.
- **Rule:** `coa.sync` does not round values. PostgreSQL rounds `numeric` columns on write, so the fingerprint follows the plugin's value, not the stored value.
- **Rule:** The fingerprint includes `source_key` and excludes nothing else, because records hold no bookkeeping field (E01 AD-16).
- **Why:** A later change to the canonical form updates each row once. That cost is accepted, so the form carries no version number.

### AD-23 — Read model: mapped subset, read-only session
- **Binds:** E02, E03, E04
- **Prevents:** writes through the ORM; a fixture schema that drifts from the mapped classes.
- **Rule:** `coa.oscar` maps only tables and columns that a plugin or `coa` uses.
- **Rule:** `tests/fixtures/oscar_schema.sql` holds exactly the mapped tables and columns. A test compares the two.
- **Rule:** `oscar_session()` opens one transaction with isolation level `REPEATABLE READ` and `READ ONLY`.
- **Rule:** `coa refresh` runs the whole `transform` call inside that one transaction, so the plugin reads one consistent Oscar state.
- **Rule:** A test connects as a `SELECT`-only role. The test shows that `transaction_read_only` is `on` and that an `INSERT` through `oscar_session()` fails (INV-1).

### AD-24 — Run rows live outside the data transactions
- **Binds:** E02, E04
- **Prevents:** a failed run leaving no trace; a crashed run counted as running forever.
- **Rule:** `coa.cli` takes the run lock before it inserts the run row.
- **Rule:** `coa.cli` writes the run row in its own short transactions: once at start, once at end.
- **Rule:** IF another run holds the lock, THEN `coa.cli` logs the skip, inserts a `skipped` row and exits 0 (E02-REQ-22).
- **Rule:** IF an unexpected exception occurs after transform, THEN `coa.cli` logs `refresh failed`, marks the row `failed` with the applied counts and exits 1, so no run that holds the lock leaves its row `running`.
- **Rule:** WHEN a run takes the lock, `coa.cli` sets older `running` rows of the same command to `abandoned`.
- **Rule:** IF a run fails after phase 1 starts, THEN `coa.cli` records the applied counts, not the planned counts.
- **Rule:** `coa.cli` binds `run_id` in `structlog` context variables, so every log line carries it (E02-REQ-24).

### AD-25 — One advisory lock key per command
- **Binds:** E02, E04
- **Prevents:** two commands sharing a lock; a lock released by a pooled connection.
- **Rule:** `coa.cli` holds `pg_try_advisory_lock(<key>)` on one dedicated connection for the whole run.
- **Rule:** Each command has one fixed `bigint` key, declared in `coa.cli`. E04 adds its keys beside the `refresh` key.

### AD-26 — File access stays under the document root
- **Binds:** E02, E04
- **Prevents:** reads outside Oscar's document directory; any write under it (INV-2).
- **Rule:** `open_document` resolves `COA_OSCAR_DOCUMENT_ROOT / source_path`, symbolic links included.
- **Rule:** IF the resolved path is not inside the resolved root, THEN `open_document` raises and opens nothing.
- **Rule:** `open_document` opens files in mode `rb` only.

### AD-27 — The stub plugin is a path dependency
- **Binds:** E02, E03
- **Prevents:** a stub that only works from inside `coa`; a stub shipped to institutions.
- **Rule:** The stub lives in `tests/plugins/stub/` as package `coa_stub`, with its own `pyproject.toml` and entry point `stub`.
- **Rule:** The root `pyproject.toml` lists `coa_stub` in the `dev` dependency group, from its path through `tool.uv.sources`.
- **Rule:** The end-to-end test runs `coa refresh` with `COA_INSTITUTION=stub` against the fixture Oscar schema (E02-REQ-25).
- **Rule:** Tests that delete rows set `COA_MAX_DELETE_RATIO=1`. One test keeps the default and shows the guard fails the run without writing.

**Invariant check:**

- **INV-1:** holds by AD-23 and the `SELECT`-only role.
- **INV-2:** holds by AD-26. COA writes nothing under the document root.
- **INV-5:** holds. `coa` holds no scope rule. The stub exercises the interface (AD-27).
- **INV-6:** holds by AD-20 and AD-27.
- **INV-7:** holds. Phase 3 sets `deleted_at` and `updated_at` only. `coa.sync` issues no `DELETE`.
- **INV-8:** holds by AD-21 and the E01 unique pair.
- **INV-10:** holds. `coa refresh` imports nothing from `coa.extraction`.
- **SC-2, SC-3:** binary. The run row counts serve SC-2. The stub job serves SC-3.


## Stack
E02 adds two dependencies, both pinned by the spine (checked 2026-12-06, not checked again here):

| Name | Version |
|---|---|
| Typer | 0.29.3 |
| structlog | 26.1.0 |


## Spine impact and deferred
**Spine amendments:**

- **Contract index, row Oscar read model:** canonical path `src/coa/oscar/`, design: this document.
- **Contract index, row Plugin interface:** canonical path `src/coa/plugins/`, design: this document.
- **Open questions, Paris 1 volume:** answered in order of magnitude (Codebase grounding). The shortest refresh interval moves to E03, which runs the first full Paris 1 refresh.
- **Operational envelope, Refresh interval:** "E02 measures it" becomes "E03 measures it".

**E01 code amendment:** split `TargetSettings` into `TargetConnectionSettings` (`target_database_url`) and `TargetSettings` (adds `cdb_role`). Migrations keep `TargetSettings`.

**Ticket amendments:**

- **Notes, read model tables:** add `project_discipline`.
- **Notes, settings:** add `COA_OSCAR_TIMEZONE` and `COA_SOURCE_SYSTEM`.

**Hand-offs to E03:**

- Activities without a project exist. Superseded by the E03 epic decision of 2026-12-15: they are out of Paris 1 scope ([E03 tech design](../../epic-paris1-plugin/arch-epic-paris1-plugin/arch-epic-paris1-plugin.md), AD-29).
- `activity.numbers` is serialized PHP. Superseded by the E03 epic decision of 2026-12-15: the only funding identifier is `activity.oscarnum`, and the Paris 1 plugin does not read `activity.numbers`.
- `contractdocument.location` may hold a URL. The plugin returns only local file versions. E03 also leaves out deleted versions (`status = 5`, E03 AD-34).

**Deferred to `bmad-build`:** file names inside each module, fixture rows, the stub's records, the CI job layout, and the `structlog` processor chain.


## Open questions

None.

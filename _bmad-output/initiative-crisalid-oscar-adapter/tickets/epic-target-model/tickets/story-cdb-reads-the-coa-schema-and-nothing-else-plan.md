---
title: 'CDB reads the coa schema and nothing else'
type: feature
ticket: '1'
created: '2026-12-15'
status: built
baseline_revision: '28b3b30ffa8b2a7729e75e25f85d34cfb67ce8c5'
route: full
route_source: auto
risk: medium
review: quick
review_source: pinned
lenses_ran: [quick]
review_loop_iteration: 0
context:
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md
  - _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Traces:** E01-REQ-01, E01-REQ-02, E01-REQ-03, E01-REQ-11; INV-3, INV-4, INV-9

**Problem:** The repository holds no code. Story 2 and every later epic need the package, CI gate, settings and a migration history that already creates the `coa` / `coa_internal` schemas, `coa_meta` and CDB's read-only access.

**Approach:** Scaffold `crisalid-oscar-adapter` (import `coa`, `src/` layout, uv), add a GitHub Actions CI running ruff, `mypy --strict` and pytest on PostgreSQL 16 and 18 testcontainers, and the Alembic history `0001_schemas` and `0002_coa_meta_and_grant` under `src/coa/target/migrations/`.

## Boundaries & Constraints

**Always:**
- INV-3: the CDB role gets `USAGE` on `coa` and `SELECT` on its current and future tables, nothing on `coa_internal`, no write privilege (AD-18).
- INV-4: no institution data or secrets in the repository; test roles and passwords are synthetic and live only in tests.
- INV-9: only Alembic migrations change schema `coa`; one linear history, version table in `coa_internal` (AD-17).
- Migrations run as the owner role of `COA_TARGET_DATABASE_URL`; the CDB role must already exist, and a missing role fails the migration with its name in the error.
- Every revision has a working `downgrade`.

**Never:**
- The seven target tables, `records.py`, `vocab.py`, `version.py`, writing `coa_meta.model_version`, the autogenerate-diff test: story 1.2.
- Creating the CDB role in a migration (needs superuser).
- Other epics' modules (`cli`, `oscar`, `plugins`, `sync`, `extraction`), Oscar access, `git push`.

## I/O & Edge-Case Matrix

| ID | Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----|----------|--------------|---------------------------|----------------|
| E01-REQ-03 | Fresh upgrade | Empty PG 16 / 18, CDB role exists | `upgrade head` creates `coa`, `coa_internal`, `coa.coa_meta`; `alembic_version` in `coa_internal` | No error expected |
| E01-REQ-11 | CDB reads | Connected as CDB role after head | `SELECT` on `coa.coa_meta` succeeds | No error expected |
| INV-3 | CDB writes | CDB role tries `INSERT`/`UPDATE`/`DELETE`/`TRUNCATE` on `coa.coa_meta`, `CREATE TABLE` in `coa` | Each refused | Permission denied |
| INV-3 | CDB reaches internal | CDB role selects `coa_internal.alembic_version` | Refused | Permission denied |
| E01-REQ-11 | Future table | Owner creates a new table in `coa` after head | CDB role can `SELECT` it | No error expected |
| E01-REQ-11 | Missing role | `COA_CDB_ROLE` names no existing role | `upgrade` fails; message contains the role name; `coa_meta` not created | Raised error, transaction rolled back |
| INV-9 | Round trip | `upgrade head` → `downgrade base` → `upgrade head` | Succeeds; after base no `coa` schema and no CDB privilege remains | No error expected |

</frozen-after-approval>

## Code Map

Greenfield: the repo holds only `AGENTS.md`, `docs/`, `_bmad*/`, `.gitignore`. No conventions exist beyond the spine (Consistency conventions, Stack, Structural seed). Local tools: uv 0.13.8, Python 3.14.11, Docker 29 (testcontainers works locally). Remote is GitHub (`CRISalid-esr/crisalid-oscar-adapter`), no `.github/` yet.

- `docs/intent.md`, `_bmad-output/` -- do not change.
- `.gitignore` -- extend (caches, `.env`), keep existing lines.

## Tasks & Acceptance

**Execution:**
- [x] `pyproject.toml`, `uv.lock`, `.python-version` -- package `crisalid-oscar-adapter`, `requires-python >=3.14`, uv build backend; deps `sqlalchemy`, `psycopg[binary]`, `alembic`, `pydantic-settings` pinned `~=` to spine versions; dev group `pytest`, `testcontainers[postgres]`, `ruff`, `mypy`; ruff and `mypy strict` config; lock with uv -- E01-REQ-01.
- [x] `src/coa/__init__.py`, `src/coa/py.typed`, `src/coa/target/__init__.py` -- package skeleton -- E01-REQ-01.
- [x] `src/coa/target/settings.py` -- `TargetSettings(BaseSettings)`, prefix `COA_`, optional `.env`: `target_database_url`, `cdb_role` -- settings the migrations need.
- [x] `src/coa/target/tables.py` -- one `MetaData`, schema constants `COA = "coa"`, `COA_INTERNAL = "coa_internal"`, `coa_meta` Table (`id smallint pk CHECK id = 1`, `model_version text not null`, `migrated_at timestamptz not null`) -- seam story 2 extends.
- [x] `alembic.ini`, `src/coa/target/migrations/{env.py,script.py.mako}` -- `script_location = coa.target:migrations`; env takes the URL and CDB role from `config.attributes["settings"]` when given, else `TargetSettings()`; ensures `coa_internal` exists, `version_table_schema="coa_internal"`, `target_metadata`, one transaction per run -- AD-17.
- [x] `src/coa/target/migrations/versions/0001_schemas.py` -- create `coa`, `coa_internal`; downgrade drops `coa` -- E01-REQ-03.
- [x] `src/coa/target/migrations/versions/0002_coa_meta_and_grant.py` -- check the role in `pg_roles` (raise naming it), create `coa_meta`, `GRANT USAGE ON SCHEMA coa`, `GRANT SELECT ON ALL TABLES IN SCHEMA coa`, `ALTER DEFAULT PRIVILEGES FOR ROLE current_user IN SCHEMA coa GRANT SELECT ON TABLES`; downgrade revokes all three and drops `coa_meta` -- E01-REQ-11, AD-18.
- [x] `tests/conftest.py`, `tests/integration/test_migrations.py` -- PG container per session (image from `COA_TEST_POSTGRES_IMAGE`, default `postgres:18`), create a synthetic `coa_cdb` LOGIN role, fixture running alembic upgrade/downgrade on a fresh database per test; cover every matrix row.
- [x] `.github/workflows/ci.yml` -- on push and pull_request: setup-uv, `uv sync --locked`, `ruff check`, `ruff format --check`, `mypy`, pytest; matrix PG `16`, `18` -- E01-REQ-02.
- [x] `docker/compose.dev.yaml`, `.env.example`, `README.md` -- PG 18 dev service, settings with placeholder values, short run/test instructions -- spine Structural seed.

**Acceptance Criteria:**
- E01-REQ-01: WHEN `uv sync` runs, the system shall install `crisalid-oscar-adapter` with `import coa` working.
- E01-REQ-02: WHEN a change is pushed, CI shall run ruff, `mypy --strict` and pytest against PostgreSQL 16 and 18, and fail on any of them failing.
- E01-REQ-02: the maintainer pushes the branch and confirms the CI run is green (HITL).

## Implementation Notes

- Tests migrate as a synthetic non-superuser `coa_owner` that owns each fresh test database, so the grants are proven without superuser rights.
- All pending revisions run in one transaction: a missing CDB role in `0002` also rolls back `0001`.
- `0001` downgrade uses plain `DROP SCHEMA coa` (no `CASCADE`), so stray tables block it instead of being dropped.
- `env.py` refuses offline (`--sql`) mode, since `0002` queries `pg_roles`.
- Added `docker/init-cdb-role.sql` so the dev compose database has the CDB role the migrations require.
- Ruff excludes `.claude`, `_bmad`, `_bmad-output` (tooling scripts, not project code).

## Plan Change Log

## Review Triage Log

**Pass 1 (quick lens):** high 0, medium 3, low 3, false 1, maybe-false 0.

| # | Finding | Verdict | Route | Evidence / action |
|---|---------|---------|-------|-------------------|
| 1 | `0002` builds `coa_meta` from the live `tables.py` Table | medium | patch | `coa_meta.create(bind)` emits whatever `tables.py` holds at run time; story 1.2 extends `tables.py`, so `0002` would drift. Patched: inline `op.create_table` / `op.drop_table`. |
| 2 | Round-trip test cannot catch a `0002` downgrade that revokes nothing | medium | patch | Downgrading to base also runs `DROP SCHEMA coa`, which removes the schema grants and its `pg_default_acl` rows; the assertions pass whatever `0002` does. Patched: new test downgrades to `0001` and checks USAGE and default ACL are gone. |
| 3 | `include_schemas=True` without a name filter in `env.py` | medium | defer | Harmless in story 1 (no autogenerate); story 1.2's no-diff check would reflect `public` and stray tables. Noted on ticket 2. |
| 4 | Dev compose and init SQL hold role passwords | false | reject | `change-me` placeholders for a local container are not secrets; INV-4 forbids institution data and secrets, which these are not. |
| 5 | uv floor below spine's 0.13.13 | low | reject | The spine's figure is the version current when checked, not a feature floor; the build and tests run on uv 0.13.8, which README states truthfully. |
| 6 | `env.py` creates `coa_internal` on every command | low | reject | Only `coa_internal`, never `coa`; harm needs a wrong URL, and the fix adds branching. |
| 7 | `0002` downgrade revokes from the currently configured role | low | reject | Needs the role setting changed between upgrade and downgrade; a dropped role fails loudly, which is correct; fixing needs stored state. |
| — | `script.py.mako` unused `sa` import (own check) | low | patch | A generated empty revision fails ruff F401. Patched: `# noqa: F401`. |

## Design Notes

- **Settings live in `coa.target`.** The spine forbids `coa.target` importing other COA modules, and `env.py` sits inside it. `COA_SOURCE_SYSTEM` is left to E02's `coa.sync`, its first user, so Alembic does not demand an unused variable.
- **`coa_internal` before the version table.** Alembic creates `alembic_version` before running `0001`, so `env.py` runs `CREATE SCHEMA IF NOT EXISTS coa_internal`. `0001` uses `IF NOT EXISTS` for both; its downgrade drops only `coa` (dropping `coa_internal` would drop the version table mid-run).
- **Role check and quoting.** Look up with a bound parameter; quote the name in `GRANT` via the dialect's `identifier_preparer.quote`.
  ```python
  if not bind.execute(text("select 1 from pg_roles where rolname = :r"), {"r": role}).scalar():
      raise RuntimeError(f"CDB role {role!r} does not exist; create it before migrating")
  ```
- **`coa_meta` stays empty** in story 1; `0003` writes `model_version` with `TARGET_MODEL_VERSION` (story 1.2, AD-17).
- **Dependencies:** only what story 1 imports; later epics add Typer, structlog, openai, Kreuzberg when they first use them.

## Verification

**Commands:**
- `uv sync --locked` -- expected: success.
- `uv run ruff check . && uv run ruff format --check .` -- expected: clean.
- `uv run mypy` -- expected: no errors (strict).
- `uv run pytest` and `COA_TEST_POSTGRES_IMAGE=postgres:16 uv run pytest` -- expected: all green on both.

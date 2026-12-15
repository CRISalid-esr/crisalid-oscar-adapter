# crisalid-oscar-adapter

Exposes an institution's Oscar research-project data, in a published target model,
for import into the CRISalid knowledge graph. Purpose and constraints: [`docs/intent.md`](docs/intent.md).

The import package is `coa`. The target model lives in schema `coa` of an intermediate
PostgreSQL database; CDB reads that schema and nothing else.

## Requirements

- [uv](https://docs.astral.sh/uv/) 0.13 or later (installs Python 3.14)
- PostgreSQL 16 or later for the intermediate database
- Docker, for the tests and the development database

## Run

```bash
uv sync
cp .env.example .env          # then set the values
docker compose -f docker/compose.dev.yaml up -d   # development database (PostgreSQL 18)
uv run alembic upgrade head   # migrate the intermediate database
```

`COA_TARGET_DATABASE_URL` is the owner connection of the intermediate database
(`postgresql+psycopg://...`). Migrations run as that role. `COA_CDB_ROLE` names the role CDB
connects as: it must already exist, and the migrations grant it read access to schema `coa`.

## Test

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest                                          # PostgreSQL 18 testcontainer
COA_TEST_POSTGRES_IMAGE=postgres:16 uv run pytest      # PostgreSQL 16
```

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

## Refresh

```bash
uv run coa refresh
```

`coa refresh` reads the institution's Oscar scope through the plugin named by
`COA_INSTITUTION` and writes it to schema `coa`. Exit codes: `0` succeeded or skipped, `1`
failed, `2` configuration error.

- **Lock:** one refresh at a time. A run holds a PostgreSQL advisory lock on the intermediate
  database; a run that finds it held logs `refresh skipped` and exits `0`.
- **Run table:** each run that reaches the lock writes one row to `coa_internal.run`
  (status `running`, `succeeded`, `failed`, `skipped` or `abandoned`), with per-table counts
  and totals of the rows it wrote and, on failure, the exception class and message. A
  `running` row left by a dead run becomes `abandoned` at the next run. CDB cannot read it.
- **Logs:** every stdout line is one JSON object carrying the run's `run_id`, the `id` of its
  run row.

## Extract descriptions

```bash
uv run coa extract generate
```

`coa extract generate` reads, for each project with new work, the live file versions of the
types in `COA_EXTRACT_DOCUMENT_TYPES` (through `COA_OSCAR_DOCUMENT_ROOT`, read only), turns
PDF, DOCX and XLSX into text with Kreuzberg (no OCR), and asks the ILaaS model of
`COA_LLM_*` once per project. It writes three language maps to `coa.project`:
`public_description` and `internal_description` (copied from the documents) and
`generated_description` (a summary in `COA_EXTRACT_GENERATED_LANGUAGES`), with
`extraction_source_keys`, `extraction_model`, `extraction_prompt_version` and `extracted_at`.
The Oscar `description` is left as it is, and `coa refresh` never touches these columns.
Exit codes: `0` succeeded or skipped, `1` failed, `2` configuration error (a missing or
invalid setting, or an invalid prompt template), raised before any database connection.

- **Work:** a project is processed once per set of file versions and configuration (prompt
  template, model, languages, limits). Each processed project gets one row in
  `coa_internal.extraction_attempt`: `written`, `rejected` (no JSON object or an answer that
  fails validation; the reason holds no answer text) or `no_text` (no readable document, no
  model call). Only `written` changes the project's columns.
- **Record files:** one JSON file per processed project under `COA_EXTRACT_OUTPUT_DIR`
  (`<source_system>/<project key>.json`), with the model's raw answer and the documents used,
  never their text. They hold institution data: keep them on the server.
- **Prompt:** the packaged `src/coa/extraction/default_prompt.md` states what to extract and
  what marks a passage as public. An institution replaces it with
  `COA_EXTRACT_PROMPT_TEMPLATE`; `$documents` and `$response_format` are required, and
  `$generated_languages`, `$generated_max_chars`, `$project_name` and `$project_acronym` are
  available. Write a literal `$` as `$$`.
- **Lock, run table, logs:** as for `coa refresh`, with its own lock and run rows of command
  `extract generate`.

## Test

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest                                          # PostgreSQL 18 testcontainer
COA_TEST_POSTGRES_IMAGE=postgres:16 uv run pytest      # PostgreSQL 16
```

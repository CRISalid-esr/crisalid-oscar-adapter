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

### Browse the development database

To browse the database in a web UI, run [Adminer](https://www.adminer.org/) on the dev
compose network:

```bash
docker run -d --name coa-adminer --network coa-dev_default -p 8080:8080 \
  -e ADMINER_DEFAULT_SERVER=target-db adminer
```

Open http://localhost:8080 and log in as System `PostgreSQL`, Server `target-db`, Username
`coa_owner`, Password `change-me`, Database `coa`. Remove the container with
`docker rm -f coa-adminer`. A desktop client (PyCharm, DBeaver, `psql`) can instead connect
to the port published in `docker/compose.dev.yaml`.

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
uv run coa extract generate --retry-rejected   # also projects rejected at their current work
```

`coa extract generate` reads, for each project with new work, the live file versions of the
types in `COA_EXTRACT_DOCUMENT_TYPES` (through `COA_OSCAR_DOCUMENT_ROOT`, read only), turns
PDF, DOCX and XLSX into text with Kreuzberg (no OCR), unpacking other zip archives into a
temporary directory outside Oscar's, and asks the ILaaS model of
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
  model call). Only `written` changes the project's columns. A rejected project is not
  processed again until its work changes, or in a run with `--retry-rejected`, whose attempt
  rows are marked `retried`.
- **Zips and large files:** each PDF, DOCX and XLSX entry of a zip file version is a document
  of its own (`<file name> / <entry>` in the prompt); a zip inside a zip is `unsupported`.
  A zip whose unpacked bytes exceed `COA_EXTRACT_MAX_UNZIPPED_BYTES`, or with an absolute or
  `..` entry path, is `rejected_archive`; a document or entry over
  `COA_EXTRACT_MAX_FILE_BYTES` is `rejected_file`. The project's other documents are still
  read. The temporary directory is deleted when the project is done, even on error.
- **ILaaS failures:** a timed-out call or HTTP 400 (for example a context too long) rejects
  the project with a reason and the run goes on. A connection error or HTTP 401, 403, 429 or
  5xx, after the client's `COA_LLM_HTTP_RETRIES`, means ILaaS is unavailable: the run stops
  as `failed` (log `ilaas unavailable`, exit 1) and the project in progress gets no attempt
  row, so the next run takes it again. Reasons and logs never hold the response body.
- **Run cap:** one run starts at most `COA_EXTRACT_MAX_PROJECTS_PER_RUN` projects, never
  extracted first; the rest wait for the next run.
- **Run counts:** on `succeeded` and `failed` runs, `run.counts` holds `files_processed`
  (file versions opened, a zip as one), `projects_written`, `projects_rejected`,
  `projects_no_text` and `projects_pending` (projects with work left, the interrupted one
  included); `created` to `restored` stay null.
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

### Release gate (SC-4)

Run by a person on a local copy of the institution's data, outside the repository; nothing
from it is committed.

1. Run `coa refresh` on the local Oscar copy.
2. Ask the institution running ILaaS for its quota and the model's context window; set
   `COA_EXTRACT_MAX_PROJECTS_PER_RUN` and `COA_EXTRACT_MAX_INPUT_CHARS` to fit.
3. Set `COA_LLM_*` for ILaaS and `COA_EXTRACT_DOCUMENT_TYPES` (Paris 1: `25`).
4. Run `coa extract generate` until its run row shows `projects_pending` 0, then once with
   `--retry-rejected`.
5. Check that no live project with a readable file of those types lacks a generated
   description in `fr` or `en`:

   ```sql
   select p.source_key from coa.project p
   where p.source_system = :source_system and p.deleted_at is null
     and not (p.generated_description ? 'fr' and p.generated_description ? 'en')
     and (select a.status from coa_internal.extraction_attempt a
          where a.source_system = p.source_system and a.project_key = p.source_key
          order by a.created_at desc, a.id desc limit 1) in ('written', 'rejected');
   ```

   A latest attempt `no_text` means no readable file; no attempt means no file of those
   types.

   A project listed here fails the gate until a prompt or settings change clears it. Record
   the runs, the rejected projects and any change in the epic's Notes.

## Test

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest                                          # PostgreSQL 18 testcontainer
COA_TEST_POSTGRES_IMAGE=postgres:16 uv run pytest      # PostgreSQL 16
```

---
title: "LLM extraction of the project description — Epic Technical Design"
template: arch-epic
label: "Epic Technical Design"
version: 1.1.0
status: final
created: "2026-12-16"
updated: "2026-12-16"
view: offer
sources:
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-llm-extraction/epic-llm-extraction.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-llm-extraction/.memlog.md
  - _bmad-output/initiative-crisalid-oscar-adapter/initiative-crisalid-oscar-adapter.md
  - _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/arch-epic-paris1-plugin/arch-epic-paris1-plugin.md
  - "Live code: src/coa/target (tables.py, records.py, version.py, migrations 0001-0004), src/coa/sync/refresh.py, src/coa/oscar/documents.py, src/coa/cli.py, pyproject.toml"
  - "crisalid-agents (local read-only checkout): common/llm.py, trm/llm.py, trm/config.py, trm/expansion_prompt.md, tests/fake_llm.py, pyproject.toml"
  - "PyPI, checked 2026-12-16: langchain-openai, langchain-core, openai, kreuzberg"
---

# LLM extraction of the project description — Epic Technical Design

## Table of Contents

- [Context and inherited spine](#context-and-inherited-spine): epic, OKR, invariants, binding decisions
- [Codebase grounding](#codebase-grounding): shipped code E04 builds on, the CRISalid agents LLM pattern
- [Story seam contracts](#story-seam-contracts): settings, prompt variables, response schema, record file, module layout
- [Data schema and migrations](#data-schema-and-migrations): extraction columns on `project`, `extraction_attempt`, migration 0005
- [Component and state flows](#component-and-state-flows): one run, one project, failure paths
- [AI and probabilistic boundaries](#ai-and-probabilistic-boundaries): validation, cost bounds, injection, release gate
- [Invariants and decisions](#invariants-and-decisions): AD-38 to AD-48
- [Stack](#stack): `langchain-openai`, `kreuzberg`
- [Spine impact and deferred](#spine-impact-and-deferred): AD-6 amendment, epic wording to update, work left to the build
- [Open questions](#open-questions)

## Context and inherited spine

- **Epic:** [LLM extraction of the project description](../epic-llm-extraction.md), requirements E04-REQ-01 to E04-REQ-26.
- **Parent:** [initiative](../../../initiative-crisalid-oscar-adapter.md), capability E04.
- **Spine:** [architecture spine](../../../../arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md).
- **Siblings:** [E01](../../epic-target-model/arch-epic-target-model/arch-epic-target-model.md) (AD-11 to AD-18), [E02](../../epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md) (AD-19 to AD-27), [E03](../../epic-paris1-plugin/arch-epic-paris1-plugin/arch-epic-paris1-plugin.md) (AD-28 to AD-37).
- **OKR:** scientific descriptions extracted (SC-4). Passable: every in-scope project with a readable configured-type file gets a generated description, plus public and internal ones where its documents hold them. Binary; no numeric bound.
- **Invariants:** Oscar read only (INV-1), Oscar unchanged (INV-2), generic common code (INV-5), versioned contract (INV-9), refresh never waits on the LLM (INV-10).

**Binding decisions:**

| Decision | What it fixes here |
|---|---|
| Extraction outside refresh (AD-6, amended by this design) | `coa extract generate` alone calls ILaaS and writes extraction columns, record files and work state |
| Soft deletes, `updated_at` (AD-4) | `generate` sets `updated_at` when it writes extraction columns; deleted rows are skipped |
| One-shot commands, own lock (AD-5, AD-25) | New advisory key for `extract generate`; a concurrent second run exits 0 |
| Semver contract (AD-10, AD-17) | New `coa` columns come by Alembic migration with a version bump |
| CDB grant by migration (AD-18) | Table-level grant on `coa.project` already covers new columns |
| Records carry business data only (AD-16) | Extraction columns stay out of `ProjectRecord`, so refresh fingerprints exclude them |
| Run rows outside data transactions (AD-24) | Run counts go in `run.counts` |
| File access under the document root (AD-26) | `generate` reads files only through `open_document()` |

## Codebase grounding

**Shipped COA code E04 builds on:**

- `coa.target.tables.project` has `description` (the Oscar value) and no extraction column. `file_version` reaches a project through `funding_key` → `funding.project_key`, and carries `source_path`, `file_name`, `mime_type`, `source_document_type_id` and `_label`, `uploaded_at` and `deleted_at`.
- `coa.sync.refresh._write` updates only the columns of the record it writes (`_update_params`). Columns a record does not carry stay untouched, so refresh leaves extraction columns alone without new code.
- `coa.target.version.TARGET_MODEL_VERSION` is `0.1.0`. Migrations `0001` to `0004` exist; `0004` creates `coa_internal.run` with a free `counts` JSONB.
- `coa.oscar.documents.open_document(source_path)` opens a file in `rb` mode under `COA_OSCAR_DOCUMENT_ROOT` and refuses paths that leave the root.
- `coa.cli` has one command, `refresh`, with its lock key, run row helper and structlog setup. Settings classes use `pydantic-settings`, prefix `COA_`, optional `.env`.
- `pyproject.toml` has neither `openai` nor `kreuzberg` yet.

**How CRISalid agents call the LLM** (read in the local checkout; the batch `trm` pipeline is the closest match to a COA batch command):

- `common/llm.py` builds a `langchain_openai.ChatOpenAI` with `model`, `api_key`, `base_url` from the environment (`MODEL`, `API_KEY`, `LLM_API_BASE`) and `temperature=0`. A batch job may pass its own model name.
- Prompts are Markdown files rendered with stdlib `string.Template` (`$variable`). The file holds the task and the JSON shape of the answer.
- `trm/llm.py` `StructuredLLM` sends one `SystemMessage` ("answer with valid JSON only") and one `HumanMessage` (the rendered prompt). It parses the answer leniently: fenced block, else first `{` to last `}`. IF the answer has no valid JSON object, THEN it sends the answer back with "Your answer was not a valid JSON object. Answer again with the JSON object only.", up to `llm_retries` (default 2) more times. It uses no provider structured-output feature.
- Tests never call a real LLM: `tests/fake_llm.py` is a scripted `BaseChatModel` returning queued answers, injected where the real model goes.

## Story seam contracts

### Module layout

```
src/coa/extraction/
  settings.py      # ExtractionSettings, LLMSettings
  config.py        # load template, check variables, prompt_version, config_version (AD-39, AD-40)
  documents.py     # in-scope file versions per project, zip unpacking, TextExtractor + Kreuzberg (AD-44)
  llm.py           # build_chat_model, StructuredLLM, parse_json_object (AD-42)
  response.py      # ExtractionResponse, normalisation (AD-43)
  records.py       # record file writer (AD-47)
  work.py          # work keys, pending projects, attempt rows, column writes (AD-40, AD-41, AD-48)
  run.py           # generate(): the per-project loop, counts, cap, failure classes (AD-45, AD-46)
  default_prompt.md
```

`coa.cli` gains a Typer sub-app `extract` with one command, `generate`; it owns the lock, the run row and exit codes, as for `refresh`.

### Settings

All `COA_`-prefixed, read by `pydantic-settings` (spine convention). The `COA_LLM_*` names mirror the CRISalid agents names `LLM_API_BASE`, `API_KEY`, `MODEL`.

| Setting | Type, default | Meaning |
|---|---|---|
| `COA_TARGET_DATABASE_URL` | URL, required | Existing; owner connection to the intermediate database |
| `COA_SOURCE_SYSTEM` | text, required | Existing; `generate` reads only rows of this `source_system` |
| `COA_OSCAR_DOCUMENT_ROOT` | path, required | Existing; root for `open_document()` |
| `COA_LLM_API_BASE` | URL, required | ILaaS OpenAI-compatible base URL |
| `COA_LLM_API_KEY` | secret, required | ILaaS key |
| `COA_LLM_MODEL` | text, required | Model name; code holds no model id |
| `COA_LLM_TIMEOUT_SECONDS` | float, 300 `[ASSUMPTION: long documents need minutes]` | Timeout of one HTTP call |
| `COA_LLM_HTTP_RETRIES` | int, 2 | `max_retries` of the client: retries on connection errors, 429 and 5xx |
| `COA_LLM_JSON_RETRIES` | int, 2 | Extra calls when an answer holds no JSON object (crisalid-agents default) |
| `COA_EXTRACT_DOCUMENT_TYPES` | comma-separated `typedocument` ids, required | Types `generate` reads (Paris 1: `25`) |
| `COA_EXTRACT_PROMPT_TEMPLATE` | path, default: packaged `default_prompt.md` | Institution prompt template |
| `COA_EXTRACT_GENERATED_LANGUAGES` | comma-separated language codes, `fr,en` | Languages of `generated_description` |
| `COA_EXTRACT_GENERATED_MAX_CHARS` | int, 1500 `[ASSUMPTION]` | Maximum length of each generated value, in characters |
| `COA_EXTRACT_MAX_INPUT_CHARS` | int, 200000 `[ASSUMPTION: about 50k tokens]` | Text budget of one project's prompt |
| `COA_EXTRACT_MAX_PROJECTS_PER_RUN` | int, 50 `[ASSUMPTION]` | Run cap; replaces `COA_EXTRACT_MAX_FILES_PER_RUN` (AD-45) |
| `COA_EXTRACT_MAX_FILE_BYTES` | int, 100 MiB `[ASSUMPTION]` | Cap on one document's bytes, zip entries included |
| `COA_EXTRACT_MAX_UNZIPPED_BYTES` | int, 200 MiB `[ASSUMPTION]` | Cap on one archive's unpacked bytes |
| `COA_EXTRACT_OUTPUT_DIR` | path, required | Record files directory; outside the repository clone (INV-4) |

### Prompt template variables

`string.Template` placeholders. `config.py` renders the template once with sample values at start-up. IF the template names an unknown variable or lacks a required one, THEN `generate` exits 1 before any ILaaS call.

| Variable | Required | Content |
|---|---|---|
| `$documents` | yes | All document texts, each after a header line `=== Document <n>: <file name>[ / <zip entry>] (<type label>) ===` |
| `$response_format` | yes | JSON skeleton of the answer, rendered by code from the response schema and the configured languages |
| `$generated_languages` | no | For example `fr, en` |
| `$generated_max_chars` | no | For example `1500` |
| `$project_name` | no | `project.name` |
| `$project_acronym` | no | `project.acronym`, or empty |

The template, not code, states what marks a passage as public (E04-REQ-14). A literal `$` in the template is written `$$`.

### Response schema

`ExtractionResponse`, Pydantic, `extra="forbid"`. Version `RESPONSE_SCHEMA_VERSION = 1`, part of the configuration version.

```json
{
  "public_description":    {"fr": "...", "en": "..."},
  "internal_description":  {"fr": "..."},
  "generated_description": {"fr": "...", "en": "..."}
}
```

- Keys are language codes: lowercase ISO 639-1, or ISO 639-3 when no 639-1 code exists (`^[a-z]{2,3}$`, after lowercasing).
- Values are strings, stripped; an empty string drops the key.
- `public_description` and `internal_description` may be `{}` (E04-REQ-26).
- `generated_description` holds exactly the configured languages (E04-REQ-25).

### Record file

One JSON file per project: `<COA_EXTRACT_OUTPUT_DIR>/<source_system>/<source_key with ':' replaced by '_'>.json`, UTF-8, indented.

- The top-level fields describe the extraction whose values the project's columns hold, or the latest attempt when no extraction was ever written.
- WHEN a later attempt ends `rejected` or `no_text`, `records.py` keeps the top-level fields and sets `last_attempt` to that attempt, in the same shape without `last_attempt`.
- WHEN a later attempt ends `written`, `records.py` replaces the whole file, and `last_attempt` is null.

```json
{
  "format": 1,
  "source_system": "oscar-paris1",
  "project_key": "oscar:activity:1234",
  "project_name": "...",
  "status": "written | rejected | no_text",
  "reason": null,
  "run_id": "uuid",
  "extracted_at": "2026-12-16T02:00:00Z",
  "model": "...",
  "prompt_version": "sha256",
  "config_version": "sha256",
  "work_key": "sha256",
  "documents": [
    {"file_version_key": "oscar:contractdocument:77", "file_name": "dossier.zip", "entry": "annexe/resume.pdf",
     "type_label": "Dossier déposé", "status": "read | unsupported | unreadable | empty | rejected_archive",
     "chars": 18342, "chars_sent": 18342}
  ],
  "llm_output": "raw text of the last answer, or null",
  "result": {"public_description": {}, "internal_description": {}, "generated_description": {}},
  "truncated_generated": ["en"],
  "last_attempt": null
}
```

The record file never holds document text, apart from what the LLM answer copies. Rejection reasons hold Pydantic errors without input values (`include_input=False`), so no document text reaches the database or the logs. It holds institution data, so it stays on the VM like the intermediate database.

### Run counts

`run.command = 'extract generate'`. `run.counts`:

```json
{"files_processed": 12, "projects_written": 9, "projects_rejected": 1, "projects_no_text": 2, "projects_pending": 140}
```

- `files_processed` counts the file versions `generate` opened, whatever their outcome; a zip counts as one.
- `projects_pending` counts projects with work left when the run ends, the interrupted project included.
- `generate` writes the counts on `succeeded` and on `failed` runs.
- `created`, `updated`, `deleted` and `restored` stay null.
- A `running` row left by a killed run becomes `abandoned` at the next start, as for `refresh` (AD-24).

## Data schema and migrations

### `coa.project`: extraction columns (contract)

| Column | Type | Null | Default | Meaning |
|---|---|---|---|---|
| `public_description` | `jsonb` | no | `'{}'` | Language → text marked public in the documents, copied |
| `internal_description` | `jsonb` | no | `'{}'` | Language → description of unclear public status, copied |
| `generated_description` | `jsonb` | no | `'{}'` | Language → LLM summary of all the documents |
| `extraction_source_keys` | `jsonb` | no | `'[]'` | Sorted `file_version.source_key` list the extraction read |
| `extraction_model` | `text` | yes | | Model name |
| `extraction_prompt_version` | `char(64)` | yes | | SHA-256 of the template |
| `extracted_at` | `timestamptz` | yes | | Time of the last write; null means never extracted |

- `CHECK (jsonb_typeof(<col>) = 'object')` on the three description columns; `CHECK (jsonb_typeof(extraction_source_keys) = 'array')`.
- Language keys are checked in Pydantic, not in SQL.
- A new language is a new key: no migration (E04-REQ-24).
- The Oscar `description` column stays as it is (E04-REQ-18).

### `coa_internal.extraction_attempt` (outside the contract)

| Column | Type | Notes |
|---|---|---|
| `id` | `bigint` identity | PK |
| `source_system`, `project_key` | `text` | The project; no FK, so a project's history survives any schema change |
| `work_key` | `char(64)` | AD-40 |
| `config_version` | `char(64)` | AD-40 |
| `file_version_keys` | `jsonb` | The set the work key hashes |
| `status` | `text` | `written`, `rejected`, `no_text` (CHECK) |
| `retried` | `boolean` | True when `--retry-rejected` made the attempt |
| `reason` | `text` | Null for `written` |
| `run_id` | `uuid` | `coa_internal.run.id` |
| `created_at` | `timestamptz` | `now()` |

Index `(source_system, project_key, created_at)`. No unique key: a project may come back to an earlier work key (AD-40).

### Migration `0005_project_extraction`

1. `ALTER TABLE coa.project ADD COLUMN` × 7, with the defaults and CHECKs above.
2. `CREATE TABLE coa_internal.extraction_attempt`.
3. Set `coa_meta.model_version` to `0.2.0`; `TARGET_MODEL_VERSION = "0.2.0"`. Added columns break no reader, so the bump is minor.

Downgrade drops the table and the seven columns. The tables in `coa.tables` and the migration stay in step, as the autogenerate test already checks.

```mermaid
erDiagram
  PROJECT ||--o{ FUNDING : receives
  FUNDING ||--o{ FILE_VERSION : attaches
  PROJECT ||--o{ EXTRACTION_ATTEMPT : "processed in (coa_internal, by key)"
  PROJECT {
    text description "Oscar value"
    jsonb public_description "lang to text"
    jsonb internal_description "lang to text"
    jsonb generated_description "lang to text"
    jsonb extraction_source_keys
    text extraction_model
    char extraction_prompt_version
    timestamptz extracted_at
  }
```

## Component and state flows

### One run

```mermaid
flowchart TD
  A[Load settings, template, config_version] -->|invalid| X1[exit 1]
  A --> B[Take lock 'coa:extg'] -->|held| X0[log skip, exit 0]
  B --> C[Insert run row]
  C --> D[Query live projects with live in-scope file versions]
  D --> E[Work key per project; keep projects whose key differs from their latest attempt]
  E --> F[Order: never extracted first, then source_key]
  F --> G{projects done < MAX_PROJECTS_PER_RUN<br>and pending left?}
  G -->|yes| H[Process one project]
  H -->|ILaaS unavailable| X2[run failed, exit 1]
  H --> G
  G -->|no| I[run succeeded, counts, exit 0]
```

### One project

```mermaid
sequenceDiagram
  participant R as run.py
  participant D as documents.py
  participant L as llm.py
  participant I as ILaaS
  participant F as record file
  participant DB as intermediate DB
  R->>D: in-scope file versions
  D->>D: open_document, unzip to temp dir, Kreuzberg text
  D-->>R: texts + per-document status (temp dir deleted)
  alt no document with status read
    R->>F: write status no_text
    R->>DB: insert attempt no_text
  else text
    R->>L: rendered prompt
    L->>I: chat completion (+ up to 2 JSON retries)
    I-->>L: answer
    L-->>R: JSON object, or no JSON
    R->>R: validate + normalise (AD-43)
    alt valid
      R->>F: write status written
      R->>DB: one transaction: update project columns + updated_at, insert attempt written
    else invalid
      R->>F: write status rejected + reason
      R->>DB: insert attempt rejected
    end
  end
```

### Failure paths

| Condition | Outcome | Retried |
|---|---|---|
| Template invalid, setting missing | Exit 1 before any ILaaS call | After the fix |
| ILaaS unavailable (AD-46) | Run stops, status `failed`, exit 1; no attempt row for the project | Next run |
| Call timeout, HTTP 400 (for example context too long) | Project `rejected`, reason recorded | New work key, or `--retry-rejected` |
| No JSON after retries, schema failure | Project `rejected` | New work key, or `--retry-rejected` |
| No document with status `read` | Project `no_text`, no ILaaS call | New work key |
| Document over `MAX_FILE_BYTES` | That document `rejected_file`; others still read | New work key |
| Project soft-deleted during the run | The update matches no row: no attempt row, not counted, logged | Never, while deleted |
| Zip over `MAX_UNZIPPED_BYTES` or with an unsafe entry path | That file version `rejected_archive`; others still read | Under a new work key |
| Record file write fails | Run fails, exit 1; nothing written to the database for the project | Next run |
| Database write fails | Run fails, exit 1; record file already says `written` | Next run, which overwrites the record file |

## AI and probabilistic boundaries

- **Deterministic around one probabilistic call.** File selection, unzipping, text extraction, budget, prompt rendering, validation, normalisation and writes are code. The only model inference is one chat completion per project (plus JSON retries).
- **Model in configuration.** `COA_LLM_MODEL` names the model; code holds no model id. The model name is part of the configuration version, so a model change creates new work.
- **Validation.** Every answer passes `ExtractionResponse` before any write (AD-43). Code checks no word-for-word match of copied values (epic Decision).
- **No tools, no retrieval.** The model has no tools and no data beyond the rendered prompt. A prompt injection inside a document can at worst put wrong text in a column whose name states its kind. No tool permission table applies.
- **Cost bounds per run.** HTTP calls ≤ `MAX_PROJECTS_PER_RUN × (1 + COA_LLM_JSON_RETRIES) × (1 + COA_LLM_HTTP_RETRIES)`. Input per call ≤ `MAX_INPUT_CHARS` plus the template and earlier answers. With the defaults: at most 450 HTTP calls, of which at most 150 return an answer, and at most 90 M input characters per run, 30 M without HTTP retries.
- **Circuit breakers.** Run cap (AD-45), file and archive size caps (AD-44), call timeout, stop on ILaaS unavailable (AD-46). `coa refresh` never calls ILaaS (INV-10).
- **Release gate (SC-4, binary).** Run `coa extract generate` on Paris 1's data until no project is pending, then once with `--retry-rejected`. Every live project with a readable type-25 file version then has `generated_description` in `fr` and `en`. A project still `rejected` fails the gate until a fix of the prompt or settings clears it. The run table reports `projects_rejected` per run; SC-4 sets no rate bound on it.
- **Offline tests.** A scripted `BaseChatModel` (pattern of crisalid-agents `tests/fake_llm.py`) and synthetic PDF, DOCX, XLSX and zip fixtures. No test calls ILaaS or uses real Oscar files (INV-4).
- **Confidentiality.** The institution runs ILaaS; COA adds no confidentiality control (spine). Files flagged `confidential` are read like the others.

## Invariants and decisions

### AD-38 — One JSONB language map per variant on `project`
- **Binds:** E04
- **Prevents:** a column per language; a schema change for a new language; a second table with its own identity and soft deletes for values with no Oscar source.
- **Rule:** `coa.project` holds `public_description`, `internal_description` and `generated_description` as JSONB objects from language code to text.
- **Rule:** An absent language key means no value in that language. `{}` means no value in any language.
- **Rule:** The extraction metadata (`extraction_source_keys`, `extraction_model`, `extraction_prompt_version`, `extracted_at`) is shared by the three variants, because one call yields all three.
- **Why:** The JSONB pattern already serves `identifiers` and `subjects` (AD-14); a language map gives one value per language by construction.

### AD-39 — Configuration is `COA_` settings plus one `string.Template` file
- **Binds:** E04
- **Prevents:** a second configuration format; template code execution; drift from the CRISalid agents prompt pattern.
- **Rule:** Extraction settings are `pydantic-settings` fields with the `COA_` prefix. No YAML or TOML file exists.
- **Rule:** The prompt template is a Markdown file with stdlib `string.Template` placeholders, the variables of [Prompt template variables](#prompt-template-variables).
- **Rule:** `generate` renders the template with sample values at start-up. IF rendering fails, THEN `generate` exits 1 before any ILaaS call.
- **Why:** crisalid-agents uses `string.Template`. It runs no code and needs no dependency, unlike Jinja2.

### AD-40 — Configuration version and work key
- **Binds:** E04
- **Prevents:** reprocessing unchanged projects; missing new work after a file or configuration change (E04-REQ-19).
- **Rule:** `prompt_version` is the SHA-256 of the template file bytes.
- **Rule:** `config_version` is the SHA-256 of the canonical JSON (AD-22 form) of `prompt_version`, `COA_LLM_MODEL`, the sorted generated languages, `GENERATED_MAX_CHARS`, `MAX_INPUT_CHARS` and `RESPONSE_SCHEMA_VERSION`.
- **Rule:** A project's file version set is the sorted `source_key` list of its live file versions, of configured types, on its live fundings.
- **Rule:** `work_key` is the SHA-256 of the canonical JSON of `{"config": config_version, "files": <set>}`.
- **Rule:** A project has work when its current `work_key` differs from the `work_key` of its latest `extraction_attempt` row, or when it has no attempt row. A project with an empty set has no work.
- **Rule:** WHERE the run has `--retry-rejected`, a project whose latest attempt is `rejected` at its current `work_key` also has work.
- **Why:** Comparing with the latest attempt, not with every past attempt, reprocesses a project whose file set or configuration returns to an earlier state. Document types stay out of `config_version`: they act through the set, so adding a type reprocesses only the projects that hold such files. Fingerprints stay out of the set: a metadata edit on a file version costs no LLM call.

### AD-41 — Work state is one attempt row per project and work key
- **Binds:** E04
- **Prevents:** per-file-version work state that no longer matches the unit of work.
- **Rule:** `coa_internal.extraction_attempt` holds one row per processed project and run, with its `work_key` and status `written`, `rejected` or `no_text`.
- **Rule:** `generate` inserts the attempt row in the same transaction as the column writes of AD-48.
- **Rule:** A run stopped by AD-46 writes no attempt row for the project in progress.

### AD-42 — The LLM call follows CRISalid agents
- **Binds:** E04
- **Prevents:** a second LLM calling pattern across CRISalid; tests that need a live endpoint.
- **Rule:** `llm.build_chat_model()` returns `langchain_openai.ChatOpenAI` with `model`, `api_key` and `base_url` from `COA_LLM_*`, and `temperature=0`.
- **Rule:** `build_chat_model()` sets `timeout=COA_LLM_TIMEOUT_SECONDS` and `max_retries=COA_LLM_HTTP_RETRIES`.
- **Rule:** `StructuredLLM.json()` sends one fixed `SystemMessage` ("answer with valid JSON only") and one `HumanMessage` holding the rendered template.
- **Rule:** `parse_json_object()` takes a fenced JSON block, else the text from the first `{` to the last `}`.
- **Rule:** IF an answer holds no JSON object, THEN `StructuredLLM` sends the crisalid-agents correction message, at most `COA_LLM_JSON_RETRIES` times.
- **Rule:** COA uses no provider structured-output feature (`response_format`, tool calls), because ILaaS endpoints vary in their support for them.
- **Rule:** COA calls the model with synchronous `invoke`, one project at a time. `run.py` receives the chat model as an argument, so tests pass a scripted `BaseChatModel`.
- **Why:** COA has no shared library with crisalid-agents. COA copies `parse_json_object` and `StructuredLLM` from `trm/llm.py` and types them for `mypy --strict`.

### AD-43 — Validation and normalisation of the answer
- **Binds:** E04
- **Prevents:** malformed or out-of-contract values in `coa` columns; losing a whole project because a generated text exceeds the limit.
- **Rule:** `response.py` validates the parsed object against `ExtractionResponse`. IF validation fails, THEN `generate` records the project as `rejected`, with the Pydantic errors without input values as reason.
- **Rule:** `response.py` lowercases and strips language keys, strips values and drops empty values before validation.
- **Rule:** IF `generated_description` lacks a configured language or holds another one, THEN validation fails.
- **Rule:** IF a generated value exceeds `GENERATED_MAX_CHARS`, THEN `response.py` cuts the value after the last sentence end within the limit, else at the limit. A sentence end is `.`, `!`, `?` or `…` followed by whitespace. `response.py` adds no ellipsis.
- **Rule:** The record file lists the languages `response.py` cut.
- **Why:** Models count characters poorly. A rejection would leave the project without a generated description until the configuration changes, against SC-4.

### AD-44 — Text extraction and the input budget
- **Binds:** E04
- **Prevents:** one large spreadsheet starving the other documents of the budget; unbounded tokens per call; zip bombs; writes under Oscar's directory.
- **Rule:** `documents.py` reads each file version through `open_document()`. `TextExtractor.extract(data, mime_type)` returns text, with Kreuzberg as the default and OCR off.
- **Rule:** `documents.py` detects the type from the content, not from Oscar's `mime_type` or the file name:
  - bytes starting with `%PDF` are PDF;
  - a zip whose `[Content_Types].xml` exists and which holds `word/` entries is DOCX, or `xl/` entries is XLSX;
  - any other zip is an archive;
  - any other file is `unsupported`.
- **Rule:** `documents.py` unpacks only top-level archives. An archive inside an archive is `unsupported`.
- **Rule:** IF a document exceeds `MAX_FILE_BYTES`, THEN `documents.py` skips that document with status `rejected_file`.
- **Rule:** IF a file version is a zip archive, THEN `documents.py` unpacks it into `tempfile.TemporaryDirectory(prefix="coa-extract-")`. The temporary directory stays open for the project only, so the context manager deletes it on success and on failure.
- **Rule:** `documents.py` counts the bytes it writes, not the sizes the archive declares. IF the count exceeds `MAX_UNZIPPED_BYTES`, or an entry path is absolute or holds `..`, THEN `documents.py` stops reading that archive and marks it `rejected_archive`.
- **Rule:** Documents keep the order of `uploaded_at`, newest first and nulls last, then `source_key`, then entry path.
- **Rule:** `MAX_INPUT_CHARS` bounds the whole `$documents` value, header lines included.
- **Rule:** `documents.py` shares the budget out: each document gets an equal share, and the share a short document leaves unused goes to the longer documents. A document over its share is cut at the share.
- **Rule:** IF no document of a project has status `read`, THEN `generate` records the project as `no_text` and makes no ILaaS call.
- **Why:** An equal share with redistribution is deterministic, keeps every document in the prompt and bounds each call.

### AD-45 — The run cap counts projects
- **Binds:** E04
- **Prevents:** a cap that does not bound cost, because one file version can be a zip of many documents and one project is one call.
- **Rule:** `COA_EXTRACT_MAX_PROJECTS_PER_RUN` replaces `COA_EXTRACT_MAX_FILES_PER_RUN`. It caps the projects one run processes, whatever their status (`written`, `rejected`, `no_text`).
- **Rule:** `generate` stops starting projects once it reaches the cap. Pending projects wait for the next run.
- **Rule:** `generate` takes projects never extracted first, then by `source_key`.
- **Why:** With AD-44, projects per run times `MAX_INPUT_CHARS` bounds each run's ILaaS input. The epic Assumption allowed a rename; the user chose it on 2026-12-16.

### AD-46 — Stop when ILaaS is unavailable, reject a bad project
- **Binds:** E04
- **Prevents:** a run that records every project as failed during an ILaaS outage; one project that blocks every later run.
- **Rule:** ILaaS is unavailable when a call ends, after the client's own retries, in a connection error or HTTP 401, 403, 429 or 5xx. This covers "ILaaS unreachable" in E04-REQ-21.
- **Rule:** IF ILaaS is unavailable, THEN `generate` stops the run with status `failed` and exits 1.
- **Rule:** IF a call times out or fails with HTTP 400, THEN `generate` records the project as `rejected` and continues.
- **Rule:** `generate` processes a rejected project again under a new work key, or in a run with `--retry-rejected`.
- **Why:** A timeout that comes back for the same large prompt would stop every run if it stopped the run; `--retry-rejected` recovers projects a passing incident rejected.

### AD-47 — One JSON record file per project, written before the database
- **Binds:** E04
- **Prevents:** a database value with no trace of what the LLM returned.
- **Rule:** For each project it processes, `records.py` writes the record file of [Record file](#record-file), whatever the status.
- **Rule:** A `rejected` or `no_text` attempt keeps the trace of the values in the columns: `records.py` writes that attempt to `last_attempt` only.
- **Rule:** `records.py` writes to a temporary file in the same directory, then renames it over the project's file.
- **Rule:** `generate` writes the record file before the database transaction. IF the record file write fails, THEN `generate` writes nothing for the project and fails the run.

### AD-48 — A write replaces all extraction columns together
- **Binds:** E04
- **Prevents:** a project that mixes variants from two extractions; stale values after a later extraction finds less.
- **Rule:** WHEN a response passes validation, `work.py` sets all seven extraction columns and `updated_at` in one statement. A variant absent from the response becomes `{}`.
- **Rule:** `generate` writes no extraction column for a `rejected` or `no_text` project. Earlier values stay.
- **Rule:** IF a project's file version set becomes empty, THEN `generate` leaves its extraction columns as they are. `extraction_source_keys` then names only deleted file versions.
- **Rule:** `generate` writes only rows with `deleted_at` null. IF the update matches no row, because refresh deleted the project during the run, THEN `generate` writes no attempt row, counts nothing and logs the skip.
- **Rule:** A project deleted later keeps its extraction columns, as all its other columns.

## Stack

Checked on PyPI on 2026-12-16.

| Name | Version |
|---|---|
| langchain-openai | 1.8.10 (brings `langchain-core` ≥ 1.9.4 and `openai` ≥ 2.45; `openai` 3.71.0 is current) |
| kreuzberg | 4.10.4. Its abi3 wheel needs glibc 2.28 or later on the Oscar VM |

`langchain-openai` replaces the spine's direct `openai` pin: COA imports no `openai` module itself.

## Spine impact and deferred

**Spine amendments (applied with this design, spine 1.1.0):**

- AD-6 rewritten: one command, no human review, no import command, three variants per language, a work key per project and file version set, the record file as trace.
- AD-4 and AD-5: `coa extract import` removed; `generate` sets `updated_at`.
- Data ownership, run table row, AI and probabilistic boundaries, deployment line, backup and cost notes, core entities diagram, Stack (`langchain-openai`), Contract index row, Capability map E04 row.
- Deferred decisions: the extraction configuration row and the "which value CDB uses" row are settled here (E04-REQ-18: COA exposes all values and adds no view). The ILaaS quota open question now bounds `COA_EXTRACT_MAX_PROJECTS_PER_RUN`.

**Epic wording for Sofia to update when refining:**

- E04-REQ-22 and the Notes Assumption: `COA_EXTRACT_MAX_FILES_PER_RUN` becomes `COA_EXTRACT_MAX_PROJECTS_PER_RUN` and counts projects (AD-45).
- E04-REQ-23: the run table also counts `projects_no_text` and `projects_pending`.
- E04-REQ-12: an over-long generated value is cut, not rejected (AD-43).
- E04-REQ-19 and E04-REQ-20: `coa extract generate --retry-rejected` processes rejected projects again at their current work key (AD-40, AD-46).
- E04-REQ-21: "unreachable" covers the unavailable cases of AD-46.

**Left to the build:**

- Kreuzberg call names and the flag that turns OCR off.
- Parsing comma-separated settings in `pydantic-settings`.
- The default prompt wording, in English, with the JSON skeleton from `$response_format`.
- The exact lock key bytes (`b"coa:extg"` proposed) and the Typer sub-app wiring.

## Open questions

- ILaaS quotas or spending limits that bound `COA_EXTRACT_MAX_PROJECTS_PER_RUN` and `COA_EXTRACT_MAX_INPUT_CHARS`, and the context window of the ILaaS model. The institution running ILaaS can answer before the first production run.

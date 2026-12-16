---
id: 1
type: story
title: "A project's documents become three traced descriptions"
parent: epic-llm-extraction
covers: [E04-REQ-01, E04-REQ-02, E04-REQ-03, E04-REQ-04, E04-REQ-08, E04-REQ-09, E04-REQ-10, E04-REQ-11, E04-REQ-12, E04-REQ-13, E04-REQ-24, E04-REQ-25, E04-REQ-26, E04-REQ-14, E04-REQ-15, E04-REQ-16, E04-REQ-17, E04-REQ-18, E04-REQ-19, E04-REQ-20, E04-REQ-29]
okrs: [SC-4]
invariants: [INV-1, INV-2, INV-5, INV-9, INV-10]
context: [_bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-llm-extraction/arch-epic-llm-extraction/arch-epic-llm-extraction.md, _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-llm-extraction/epic-llm-extraction.md, _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md, _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md]
after: [epic-oscar-reading-and-refresh]
refined: true
hitl: false
risk: high
---

# A project's documents become three traced descriptions

## Description

`coa extract generate` reads each pending project's configured-type documents, asks the LLM once, and writes the public, internal and generated descriptions per language to the project, with a record file. A project with no readable text or an invalid answer is recorded without changing its columns, and a second run skips projects whose files and configuration have not changed. Story 2 builds its failure handling, zips, run cap and counts on this command.

## Requirements

**Schema and configuration**

- **AD-38 — Extraction columns:** Migration `0005` shall add the seven extraction columns to `coa.project` with the types, defaults and `CHECK`s of the tech design.
- **AD-41 — Attempt table:** Migration `0005` shall create `coa_internal.extraction_attempt` with the columns, status `CHECK` and index of the tech design.
- **E04-REQ-24 — No fixed languages:** Migration `0005` shall store each description variant as one JSONB object keyed by language code, with no column per language.
- **INV-9 — Contract version:** Migration `0005` shall set `coa_meta.model_version` and `TARGET_MODEL_VERSION` to `0.2.0`.
- **INV-9 — Downgrade:** The downgrade of migration `0005` shall drop the attempt table and the seven columns.
- **Configuration errors:** IF a setting is missing or invalid, THEN `coa extract generate` shall exit 2 without opening an intermediate database connection.
- **AD-39 — Settings:** `coa extract generate` shall read the `COA_LLM_*` and `COA_EXTRACT_*` settings of the tech design through `pydantic-settings`.
- **AD-39 — Template check:** IF the prompt template names an unknown variable or lacks `$documents` or `$response_format`, THEN `coa extract generate` shall exit 2 before any ILaaS call.
- **E04-REQ-14 — Public rule in template:** The packaged default prompt template shall state what marks a passage as public.
- **INV-5 — No rule in code:** COA code shall hold no rule of what marks a passage as public.
- **AD-40 — Configuration version:** `coa extract generate` shall derive `config_version` from the template hash, model, generated languages, generated maximum, input budget and response schema version.

**Command**

- **AD-5 — Own lock:** `coa extract generate` shall hold its own advisory lock key, distinct from the `refresh` key, until exit.
- **AD-5 — Concurrent run skipped:** IF another `coa extract generate` holds the lock, THEN `coa extract generate` shall log the skip.
- **AD-5 — Skipped row:** IF another `coa extract generate` holds the lock, THEN `coa extract generate` shall insert a `skipped` run row.
- **AD-5 — Skip exit:** IF another `coa extract generate` holds the lock, THEN `coa extract generate` shall exit 0 without calling ILaaS.
- **AD-24 — Run row:** `coa extract generate` shall record itself in `coa_internal.run` with command `extract generate`, `running` then `succeeded` or `failed`.
- **AD-24 — Abandoned runs:** WHEN `coa extract generate` takes the lock, it shall set older `running` rows of command `extract generate` to `abandoned`.
- **AD-24 — Refresh rows untouched:** `coa extract generate` shall change no run row of command `refresh`.
- **E02-REQ-24 — JSON logs:** `coa extract generate` shall write each log line to stdout as one JSON object carrying its run row's `run_id`.

**Selection and work**

- **E04-REQ-01 — Document types:** `coa extract generate` shall read only file versions whose `source_document_type_id` is in `COA_EXTRACT_DOCUMENT_TYPES`.
- **E04-REQ-02 — Live records only:** `coa extract generate` shall skip soft-deleted projects, fundings and file versions.
- **AD-40 — Source system:** `coa extract generate` shall read only rows of `COA_SOURCE_SYSTEM`.
- **E04-REQ-19 — Process once:** `coa extract generate` shall process a project only when its current work key differs from its latest attempt's work key, or it has no attempt.
- **AD-40 — Empty set:** `coa extract generate` shall not process a project with no live in-scope file version.
- **AD-45 — Order:** `coa extract generate` shall process projects never extracted first, then by `source_key`.
- **AD-41 — Attempt row:** For each project it processes, `coa extract generate` shall insert one attempt row with work key, configuration version, file version keys, status and `run_id`.

**Documents and prompt**

- **E04-REQ-03 — Whole project:** `coa extract generate` shall send the text of all a project's readable in-scope file versions in one ILaaS call.
- **E04-REQ-04 — Text:** `coa extract generate` shall turn PDFs with a text layer, DOCX and XLSX into text through Kreuzberg, with OCR off.
- **INV-2 — Read through the root:** `coa extract generate` shall open every document through `open_document()`.
- **AD-44 — Type from content:** `coa extract generate` shall detect PDF, DOCX and XLSX from the file content, not from Oscar's MIME type or file name.
- **AD-44 — Plain zip deferred:** `coa extract generate` shall mark a zip that is neither DOCX nor XLSX `unsupported` and read no entry from it.
- **AD-44 — Unsupported files:** `coa extract generate` shall mark any other file type `unsupported` and leave it out of the prompt.
- **AD-44 — Budget:** `coa extract generate` shall keep the whole `$documents` value, header lines included, within `COA_EXTRACT_MAX_INPUT_CHARS`, shared out as the tech design says.
- **E04-REQ-29 — No text:** IF no in-scope document of a project yields text, THEN `coa extract generate` shall record the project as `no_text` and call no ILaaS.

**LLM answer**

- **AD-42 — LLM call:** `coa extract generate` shall call the model through `langchain-openai` `ChatOpenAI` at temperature 0, with model, key and base URL from settings.
- **AD-42 — JSON retries:** IF an answer holds no JSON object, THEN `coa extract generate` shall ask again, at most `COA_LLM_JSON_RETRIES` times.
- **AD-42 — No structured output:** `coa extract generate` shall use no provider structured-output feature.
- **AD-43 — Normalisation:** `coa extract generate` shall lowercase and strip language keys, strip values and drop empty values before validation.
- **E04-REQ-20 — Invalid response:** IF an answer fails `ExtractionResponse` validation or holds no JSON after retries, THEN `coa extract generate` shall record the project as `rejected`.
- **AD-43 — Reason without text:** `coa extract generate` shall record a rejection reason that holds no input value from the answer.
- **E04-REQ-25 — Generated languages:** IF `generated_description` lacks a configured language or holds another, THEN `coa extract generate` shall reject the answer.
- **E04-REQ-12 — Generated length:** IF a generated value exceeds `COA_EXTRACT_GENERATED_MAX_CHARS`, THEN `coa extract generate` shall cut it after the last sentence end within the limit, else at the limit.

**Writes**

- **E04-REQ-08 — Public description:** WHEN an answer passes validation, `coa extract generate` shall write its `public_description` map to the project unchanged.
- **E04-REQ-09 — Internal description:** WHEN an answer passes validation, `coa extract generate` shall write its `internal_description` map to the project unchanged.
- **E04-REQ-10 — Both kept:** WHEN an answer holds both public and internal values, `coa extract generate` shall write both.
- **E04-REQ-11 — Generated description:** WHEN an answer passes validation, `coa extract generate` shall write its `generated_description` map to the project.
- **E04-REQ-13 — Per language:** `coa extract generate` shall write each variant as one value per language code.
- **E04-REQ-26 — Copied languages:** WHEN an answer holds no public or internal value, `coa extract generate` shall write `{}` to that column.
- **E04-REQ-16 — Write:** WHEN an answer passes validation, `coa extract generate` shall write the source file version keys, model, prompt version and extraction time to the project.
- **AD-48 — All together:** `coa extract generate` shall write the seven extraction columns, `updated_at` and the `written` attempt row in one transaction.
- **E04-REQ-17 — Write timestamp:** WHEN `coa extract generate` changes an extraction column, it shall set the project's `updated_at`.
- **AD-48 — No write on failure:** IF a project ends `rejected` or `no_text`, THEN `coa extract generate` shall leave its extraction columns and `updated_at` unchanged.
- **AD-48 — Deleted during the run:** IF the project's row is soft-deleted when `coa extract generate` writes, THEN it shall write no attempt row and log the skip.
- **E04-REQ-18 — Both values exposed:** `coa extract generate` shall leave the project's Oscar `description` unchanged.

**Record file**

- **E04-REQ-15 — Record file:** For each project it processes, `coa extract generate` shall write the JSON record file of the tech design under `COA_EXTRACT_OUTPUT_DIR`.
- **AD-47 — Before the database:** `coa extract generate` shall write the record file before the project's database transaction.
- **AD-47 — Atomic file:** `coa extract generate` shall write the record file to a temporary file in the same directory, then rename it over the project's file.
- **AD-47 — Record file failure:** IF the record file write fails, THEN `coa extract generate` shall write nothing for the project and fail the run.
- **AD-47 — Trace kept:** WHEN a later attempt ends `rejected` or `no_text`, `coa extract generate` shall keep the file's top-level fields and set `last_attempt`.
- **AD-43 — Cut languages:** WHEN `coa extract generate` cuts a generated value, the record file shall list its language in `truncated_generated`.
- **AD-47 — No document text:** The record file shall hold no document text beyond what the LLM answer copies.

## Invariants & Boundaries

- Binding invariants: `INV-1` (Oscar read only), `INV-2` (Oscar unchanged), `INV-5` (generic common code), `INV-9` (versioned contract), `INV-10` (refresh never waits on the LLM)
- Must not change: `coa refresh` behaviour, its exit codes, run rows and fingerprints; refresh leaves the extraction columns untouched.
- Must not change: `ProjectRecord` gains no extraction field (AD-16).
- Out of this story (story 2): zip unpacking, the file size cap, classifying ILaaS errors, the run cap, `--retry-rejected` and `run.counts`. Until then any ILaaS error fails the run.

## Verification

All checks use a scripted `BaseChatModel` and synthetic fixtures; no test calls ILaaS or reads real Oscar files.

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| AD-38, AD-41, INV-9 | `alembic upgrade head`, then downgrade to `0004` | Columns, defaults, `CHECK`s and attempt table exist; `model_version` `0.2.0`; downgrade removes them; autogenerate finds no drift | Migration test |
| AD-39 | Template with `$unknown`, or without `$documents` | Exit 2 before any model call; error names the problem | CLI test |
| E04-REQ-01, -02 | Project with a type 25 PDF, a type 3 PDF, a deleted type 25 DOCX; a deleted project with files | Prompt holds only the live type 25 PDF; deleted project not processed | Integration test |
| E04-REQ-03, -04, AD-44 | Project with a PDF, a DOCX and an XLSX of type 25, wrong MIME types | One model call; `$documents` holds three headed texts; record file lists three `read` documents | Integration test |
| AD-44 | A plain zip, a PNG | Both `unsupported`; not in the prompt | Unit test |
| AD-44 | Three documents whose text exceeds the budget | `$documents` within `MAX_INPUT_CHARS`; short document whole, long ones cut | Unit test |
| E04-REQ-08, -09, -10, -13, -16, -17, AD-48 | Answer with `public_description` `{fr, en}`, `internal_description` `{fr}`, generated `{fr, en}` | Project maps equal the answer; metadata and `updated_at` set; one `written` attempt row | Integration test |
| E04-REQ-26 | Answer with no public or internal value | Both columns `{}`; generated filled | Integration test |
| E04-REQ-18 | Any written project | Oscar `description` unchanged | Integration test |
| E04-REQ-12, AD-43 | Generated `en` value over the limit | Value cut after a sentence end within the limit; record file `truncated_generated` `["en"]` | Unit test |
| E04-REQ-20, E04-REQ-25 | Answer with no JSON three times; answer missing `en` | Project `rejected`; reason without answer text; columns unchanged; record file `last_attempt` set | Integration test |
| E04-REQ-29 | Project whose only file is a PNG | `no_text`; no model call; columns unchanged | Integration test |
| E04-REQ-19 | Second run with no change; then a new type 25 file version | No model call; then one call for that project only | Integration test |
| AD-47 | Output directory not writable | Run `failed`; project columns and attempt rows unchanged | CLI test |
| AD-48 | Project soft-deleted between selection and write | No attempt row; skip logged | Integration test |
| AD-5, AD-24 | Lock held by the test; a stale `running` row | Exit 0 with a `skipped` row; later run marks the stale row `abandoned`; refresh rows untouched | CLI test |
| INV-10 | `coa refresh` after an extraction | Extraction columns and `updated_at` unchanged when no Oscar data changed | Integration test |

Verify: `uv run pytest` runs `coa extract generate` on a stub project with PDF, DOCX and XLSX fixtures and a scripted LLM, and shows the three language maps on the project, a record file, a `written` attempt row, then a second run that makes no model call.

## References

- parent — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-llm-extraction/epic-llm-extraction.md, sections Requirements, Done when
- architecture — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-llm-extraction/arch-epic-llm-extraction/arch-epic-llm-extraction.md, sections Story seam contracts, Data schema and migrations, One project, AD-38 to AD-44, AD-47, AD-48, Stack
- architecture — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md, sections AD-24, AD-25, AD-26
- architecture — _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md, sections AD-4, AD-5, AD-6

## Notes

- Decision (2026-12-16): Risk high: wrong columns reach CDB with no human review, and the migration changes the `coa` contract.
- Check beyond the criteria: install the built wheel with `kreuzberg` on a glibc 2.28 system and extract one PDF, so the Oscar VM can run it.
- Decision (2026-12-16): `coa extract generate` exits 2 on every configuration error, invalid template included, as `coa refresh` does; this replaces exit 1 in the tech design's AD-39 and failure table.

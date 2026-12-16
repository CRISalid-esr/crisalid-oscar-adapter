---
id: 2
type: story
title: "Extraction survives bad input and ILaaS failures, and Paris 1 passes the release gate"
parent: epic-llm-extraction
covers: [E04-REQ-05, E04-REQ-06, E04-REQ-07, E04-REQ-27, E04-REQ-28, E04-REQ-21, E04-REQ-22, E04-REQ-23]
okrs: [SC-4]
invariants: [INV-1, INV-2, INV-10]
context: [_bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-llm-extraction/arch-epic-llm-extraction/arch-epic-llm-extraction.md, _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-llm-extraction/epic-llm-extraction.md]
after: [1, "3.2"]
refined: true
hitl: true
risk: high
---

# Extraction survives bad input and ILaaS failures, and Paris 1 passes the release gate

## Description

On story 1's command, `coa extract generate` unpacks zips safely, rejects a project on a timed-out or refused call, stops when ILaaS is unavailable, honours the run cap and `--retry-rejected`, and counts every outcome in the run table. A person then runs it on a local copy of Paris 1's data against ILaaS until the SC-4 release gate passes, which proves the epic's Done when.

## Requirements

**Zips and large files**

- **E04-REQ-05 — Zip unpacking:** IF a file version is a zip archive, THEN `coa extract generate` shall unpack it into a `tempfile` directory outside Oscar's directories.
- **AD-44 — Zip entries read:** `coa extract generate` shall read each PDF, DOCX and XLSX entry of an unpacked archive as a document of its own.
- **AD-44 — Nested archive:** `coa extract generate` shall mark an archive inside an archive `unsupported`.
- **E04-REQ-06 — Zip cleanup:** `coa extract generate` shall delete the temporary directory when the project is done, on success and on failure.
- **E04-REQ-07 — Zip size limit:** IF the bytes written while unpacking exceed `COA_EXTRACT_MAX_UNZIPPED_BYTES`, THEN `coa extract generate` shall stop reading that archive and mark it `rejected_archive`.
- **E04-REQ-07 — Unsafe entry path:** IF an archive entry path is absolute or holds `..`, THEN `coa extract generate` shall stop reading that archive and mark it `rejected_archive`.
- **AD-44 — Rejected archive scope:** WHEN a file version is `rejected_archive`, `coa extract generate` shall still read the project's other file versions.
- **AD-44 — File size cap:** IF a document or zip entry exceeds `COA_EXTRACT_MAX_FILE_BYTES`, THEN `coa extract generate` shall skip that document with status `rejected_file`.

**ILaaS failures**

- **E04-REQ-21 — ILaaS unavailable:** IF a call ends, after client retries, in a connection error or HTTP 401, 403, 429 or 5xx, THEN `coa extract generate` shall mark the run `failed`.
- **E04-REQ-21 — Unavailable exit:** IF ILaaS is unavailable, THEN `coa extract generate` shall exit 1 and start no further project.
- **AD-41 — No attempt on stop:** IF ILaaS is unavailable, THEN `coa extract generate` shall write no attempt row and no column for the project in progress.
- **E04-REQ-28 — Bad call:** IF a call times out or fails with HTTP 400, THEN `coa extract generate` shall record the project as `rejected` with the reason.
- **E04-REQ-28 — Run continues:** WHEN `coa extract generate` rejects a project after a bad call, it shall continue with the next project.
- **AD-42 — Client limits:** `coa extract generate` shall set the client timeout to `COA_LLM_TIMEOUT_SECONDS` and its retries to `COA_LLM_HTTP_RETRIES`.
- **INV-10 — Refresh independent:** `coa refresh` shall succeed while ILaaS is unavailable.

**Run cap and retry**

- **E04-REQ-22 — Run cap:** `coa extract generate` shall start no more projects in one run than `COA_EXTRACT_MAX_PROJECTS_PER_RUN`, whatever their outcome.
- **AD-45 — Pending wait:** WHEN a run reaches the cap, `coa extract generate` shall leave the remaining projects for the next run.
- **E04-REQ-27 — Retry rejected:** WHERE a run has `--retry-rejected`, `coa extract generate` shall process each project whose latest attempt is `rejected` at its current work key.
- **AD-40 — Retry marked:** WHERE a run has `--retry-rejected`, `coa extract generate` shall set `retried` on the attempt rows of those projects.
- **AD-40 — No retry by default:** WHERE a run has no `--retry-rejected`, `coa extract generate` shall not process a project rejected at its current work key.

**Run counts**

- **E04-REQ-23 (SC-4) — Run counts:** WHEN `coa extract generate` ends `succeeded` or `failed`, it shall write `files_processed`, `projects_written`, `projects_rejected`, `projects_no_text` and `projects_pending` to `run.counts`.
- **AD-24 — Files processed:** `coa extract generate` shall count in `files_processed` every file version it opened, a zip as one.
- **AD-24 — Pending:** `coa extract generate` shall count in `projects_pending` the projects with work left at the end, the interrupted project included.
- **AD-24 — Refresh totals null:** `coa extract generate` shall leave the run row's `created`, `updated`, `deleted` and `restored` null.

**Paris 1 release gate (person)**

- **SC-4 — Gate runs:** A person shall run `coa extract generate` on Paris 1's data until nothing is pending, then once with `--retry-rejected`.
- **SC-4 — Release gate:** WHEN the gate runs end, every live Paris 1 project with a readable type 25 file shall have `generated_description` in `fr` and `en`.
- **SC-4 — Gate failure:** IF a project stays `rejected` after the gate runs, THEN the gate shall fail until a prompt or settings change clears it.

## Invariants & Boundaries

- Binding invariants: `INV-1` (Oscar read only), `INV-2` (Oscar unchanged), `INV-10` (refresh never waits on the LLM)
- Must not change: story 1's selection, validation, write and record file behaviour.
- Out of this story: OCR; extraction of other fields; any check that copied values match the documents word for word.

## Verification

Automated checks use a scripted `BaseChatModel` and synthetic fixtures. Only the release gate uses ILaaS and Paris 1 data, on the person's machine; nothing from it enters the repository (INV-4).

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E04-REQ-05, -06, AD-44 | Type 25 zip holding a PDF and a DOCX | Both read as documents with their entry paths; temporary directory gone after the project; nothing written under the document root | Integration test |
| E04-REQ-06 | Text extraction raises inside an unpacked zip | Temporary directory gone | Unit test |
| E04-REQ-07 | Zip bomb over `MAX_UNZIPPED_BYTES`; entry `../x.pdf`; absolute entry | Each `rejected_archive`; other file versions of the project still read | Unit test |
| AD-44 | Zip inside a zip; document over `MAX_FILE_BYTES` | `unsupported`; `rejected_file` | Unit test |
| E04-REQ-21, AD-41 | Scripted model raises a connection error on the second project | Run `failed`, exit 1; first project written; no attempt row for the second; counts written | CLI test |
| E04-REQ-21 | HTTP 401, 429, 503 | Same as a connection error | Unit test |
| E04-REQ-28 | Timeout on project A, HTTP 400 on project B, valid answer on C | A and B `rejected` with reasons; C written; run `succeeded` | CLI test |
| E04-REQ-27, AD-40 | Second run without, then with `--retry-rejected` | First: no call for A or B. Second: A and B processed again, attempt rows `retried` true | CLI test |
| E04-REQ-22, AD-45 | Five pending projects, cap 2 | Two processed; `projects_pending` 3; next run processes two more | CLI test |
| E04-REQ-23 (SC-4) | Run with one written, one rejected, one `no_text`, one zip | `counts` holds all five keys with matching values; refresh totals null | CLI test |
| INV-10 | ILaaS base URL unreachable | `coa refresh` succeeds | CLI test |
| SC-4 release gate | Local copy of Paris 1's data after a Paris 1 refresh; real ILaaS | After runs until `projects_pending` is 0 and one `--retry-rejected` run, a query finds no live project with a readable type 25 file lacking `fr` or `en` in `generated_description` | Manual run by a person |

Verify: on a local copy of Paris 1's data, `coa extract generate` runs until nothing is pending, then once with `--retry-rejected`, and a query shows every live project with a readable type 25 file holding a generated description in `fr` and `en`.

## References

- parent — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-llm-extraction/epic-llm-extraction.md, sections Requirements, Done when
- architecture — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-llm-extraction/arch-epic-llm-extraction/arch-epic-llm-extraction.md, sections Run counts, One run, Failure paths, AI and probabilistic boundaries, AD-40, AD-44, AD-45, AD-46, Open questions

## Notes

- Decision (2026-12-16): Risk high: an outage misclassified as a bad project rejects every project, and a zip bomb or unsafe entry could fill the disk or write outside the temporary directory.
- Person's steps: run a Paris 1 refresh on the local Oscar copy; set the `COA_LLM_*` settings for ILaaS and `COA_EXTRACT_DOCUMENT_TYPES=25`; run the gate; record in the epic's Notes the number of runs, rejected projects and any prompt or settings change.
- Check beyond the criteria: before the first run, ask the institution running ILaaS for its quota and context window, and set `COA_EXTRACT_MAX_PROJECTS_PER_RUN` and `COA_EXTRACT_MAX_INPUT_CHARS` to fit (epic Assumption).

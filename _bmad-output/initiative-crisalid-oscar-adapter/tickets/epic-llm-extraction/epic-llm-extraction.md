---
type: epic
title: "LLM extraction of the project description"
parent: initiative-crisalid-oscar-adapter
covers: [E04]
okrs: [SC-4]
invariants: [INV-1, INV-2, INV-5, INV-9, INV-10, INV-11]
sources:
  - _bmad-output/initiative-crisalid-oscar-adapter/initiative-crisalid-oscar-adapter.md
  - _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md
companions: []
after: [epic-oscar-reading-and-refresh, epic-paris1-plugin]
refined: false
risk: high
---

# LLM extraction of the project description

## Description

`coa extract generate` reads all of a project's file versions of the configured document types together, unpacks zips, turns documents into text with Kreuzberg, calls ILaaS with the prompt template, and writes intermediate files for human review. It yields three variants of the project description, each with one value per language: `public_description`, copied word for word from a passage the documents mark as public; `internal_description`, copied word for word from a description or summary whose public status is unclear; and `generated_description`, a summary the LLM writes from all the documents. `coa extract import` writes the reviewed values to the project's extraction columns, which this epic adds (spine AD-6, amended by the decisions in Notes).

## Outcome

Every in-scope project with a readable attached file gets a reviewed generated description beside its Oscar description, plus the public and internal descriptions its documents hold, in each language.

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Stories |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SC-4 | Scientific descriptions extracted | Oscar descriptions often empty or very short | Every in-scope project with a readable configured-type file gets a generated description, plus public and internal ones where its documents hold them, whatever its Oscar description | Not set (brief) | Not set (brief) | Run table counts per `coa extract generate` and `coa extract import` | Not sliced |

## Invariants

Bound by the initiative's INV-1, INV-2, INV-5, INV-9, INV-10 and INV-11.

## Requirements

- **E04-REQ-01 — Document types:** `coa extract generate` shall read only file versions whose type is listed in `COA_EXTRACT_DOCUMENT_TYPES` (AD-6).
- **E04-REQ-02 — Live records only:** `coa extract generate` shall skip soft-deleted projects and file versions (AD-6).
- **E04-REQ-03 — Whole project:** `coa extract generate` shall derive a project's descriptions from the text of all its in-scope file versions together (Decision 2026-12-16).
- **E04-REQ-04 — Text:** `coa extract generate` shall turn PDFs with a text layer, DOCX and XLSX into raw text, without OCR (AD-6).
- **E04-REQ-05 — Zip unpacking:** IF a file version is a zip archive, THEN `coa extract generate` shall unpack it into a temporary directory outside Oscar's directories (AD-6, INV-2).
- **E04-REQ-06 — Zip cleanup:** `coa extract generate` shall delete the temporary directory when the project is done, on success and on failure (AD-6).
- **E04-REQ-07 — Zip limits:** IF an archive exceeds `COA_EXTRACT_MAX_UNZIPPED_BYTES` or has an entry path leaving the temporary directory, THEN `coa extract generate` shall reject it (AD-6).
- **E04-REQ-08 — Public description:** `coa extract generate` shall fill `public_description` with a description, summary or abstract the documents mark as public, copied word for word (Decision 2026-12-16).
- **E04-REQ-09 — Internal description:** `coa extract generate` shall fill `internal_description` with a description or summary whose public status the documents leave unclear, copied word for word (Decision 2026-12-16).
- **E04-REQ-10 — Both kept:** WHEN the documents hold both a public and an unclear description, `coa extract generate` shall fill both columns (Decision 2026-12-16).
- **E04-REQ-11 — Generated description:** `coa extract generate` shall write a `generated_description` for every project with at least one readable in-scope file version (Decision 2026-12-16).
- **E04-REQ-12 — Generated length:** `coa extract generate` shall keep each `generated_description` within the maximum length the extraction configuration sets (Decision 2026-12-16).
- **E04-REQ-13 — Per language:** COA shall hold each of the three descriptions as one value per language, for any language (Decision 2026-12-16).
- **E04-REQ-24 — No fixed languages:** COA shall store a description in a new language without a schema change (Decision 2026-12-16, INV-9).
- **E04-REQ-25 — Generated languages:** `coa extract generate` shall write `generated_description` in each language the extraction configuration lists, French and English by default (Decision 2026-12-16).
- **E04-REQ-26 — Copied languages:** `coa extract generate` shall fill public and internal descriptions only in the languages the documents hold them in (Decision 2026-12-16).
- **E04-REQ-14 — Public rule in template:** The prompt template shall define what marks a description as public (Decision 2026-12-16, INV-5).
- **E04-REQ-15 — Intermediate file:** Each intermediate file shall hold the project name, the three descriptions in each language and the documents used (AD-6).
- **E04-REQ-16 — Import:** `coa extract import` shall write the reviewed values, their source file versions, model name, prompt version and extraction time to the project's extraction columns (AD-6, INV-11).
- **E04-REQ-17 — Import timestamp:** WHEN `coa extract import` changes an extraction column, it shall set the project's `updated_at` (AD-6).
- **E04-REQ-18 — Both values exposed:** COA shall keep the Oscar `description` beside the extraction columns and choose no value over another (AD-6).
- **E04-REQ-19 — Process once:** `coa extract generate` shall process each pair of a project's in-scope file version set and extraction configuration version once (AD-6 amended, Decision 2026-12-16).
- **E04-REQ-20 — Invalid response:** IF an ILaaS response fails schema validation, THEN `coa extract generate` shall record the project as `rejected` with the reason and write no intermediate file (AD-6).
- **E04-REQ-21 — ILaaS unreachable:** IF ILaaS is unreachable, THEN `coa extract generate` shall stop and exit non-zero (AD-6, INV-10).
- **E04-REQ-22 — Run cap:** `coa extract generate` shall stop a run once it reaches the limit `COA_EXTRACT_MAX_FILES_PER_RUN` sets (AD-6).
- **E04-REQ-23 (SC-4) — Run counts:** WHEN an extraction command finishes, the run table shall record files processed, intermediate files written, results rejected and files imported (AD-6).

## Done when

- For a Paris 1 project with type 25 files, `coa extract generate` writes one intermediate file with a generated description in French and in English by default, and after review `coa extract import` fills the extraction columns, whatever the Oscar description (SC-4, INV-11).
- For a project whose documents hold a public abstract and a summary of unclear status, both columns hold the texts word for word, per language.
- A second `coa extract generate` run makes no ILaaS call for a project with unchanged file versions and an unchanged configuration; a new file version on the project creates new work.
- An invalid ILaaS response is recorded as `rejected`; an unreachable ILaaS stops the run with a non-zero exit; `coa refresh` is unaffected (INV-10).
- Zip unpacking stays in a temporary directory outside Oscar's, within `COA_EXTRACT_MAX_UNZIPPED_BYTES`, and is deleted afterwards (INV-2).
- The run table counts files processed, intermediate files written, results rejected and files imported (SC-4).

## Boundaries

- Non-goal: fields other than the project description; OCR.
- Non-goal: choosing between the Oscar value and the extracted values; COA exposes them all.
- Non-goal: translating public or internal descriptions; they are copied word for word.
- Touch point: ILaaS — OpenAI-compatible endpoint the institution runs.

## References

- parent — _bmad-output/initiative-crisalid-oscar-adapter/initiative-crisalid-oscar-adapter.md, section Capabilities
- architecture — _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md, sections AD-6, AI and probabilistic boundaries, Explicitly deferred decisions

## Notes

- Decision (2026-12-16): extraction yields three variants of the project description: public, internal (public status unclear) and generated, each with one value per language.
- Decision (2026-12-16): one extraction reads all of a project's configured-type file versions together; the work key is the project's file version set plus the configuration version.
- Source conflict: spine AD-6 says one extracted field, one source file version per value, an intermediate file with one description, and work keyed by file version; the decisions above change all four. Owner: Winston, in the E04 tech design.
- Assumption: `COA_EXTRACT_MAX_FILES_PER_RUN` keeps its name and counts file versions read; the tech design may rename it.
- Decision (2026-12-16): descriptions may be in any language; no column per language. Generated descriptions use a configurable language list, French and English by default.
- Open question: the LLM may paraphrase a passage it was told to copy. Should `coa extract generate` check that each public or internal value appears word for word in the document text, and reject the result when it does not? Owner: user.

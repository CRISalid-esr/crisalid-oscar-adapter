---
type: epic
title: "LLM extraction of the project description"
parent: initiative-crisalid-oscar-adapter
covers: [E04]
okrs: [SC-4]
invariants: [INV-1, INV-2, INV-9, INV-10, INV-11]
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

`coa extract generate` reads file versions of the configured document types, unpacks zips, turns documents into text with Kreuzberg, calls ILaaS with the prompt template, and writes intermediate files for human review. `coa extract import` writes the reviewed descriptions to the project's extraction columns, which this epic adds. Each file version and configuration version pair is processed once (spine AD-6).

## Outcome

Every in-scope project with an attached file holding a description gets an extracted one beside its Oscar description, whatever the Oscar value, after a person has reviewed it.

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Stories |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SC-4 | Scientific descriptions extracted | Oscar descriptions often empty or very short | Every in-scope project with an attached file holding a description gets an extracted one, whatever its Oscar description | Not set (brief) | Not set (brief) | Run table counts per `coa extract generate` and `coa extract import` | Not sliced |

## Invariants

Bound by the initiative's INV-1, INV-2, INV-9, INV-10 and INV-11.

## Done when

- For a Paris 1 project with a type 25 file holding a description, `coa extract generate` writes an intermediate file, and after review `coa extract import` fills the extraction columns, whatever the Oscar description (SC-4, INV-11).
- A second `coa extract generate` run makes no ILaaS call for unchanged file versions and an unchanged configuration.
- An invalid ILaaS response is recorded as `rejected`; an unreachable ILaaS stops the run with a non-zero exit; `coa refresh` is unaffected (INV-10).
- Zip unpacking stays in a temporary directory outside Oscar's, within `COA_EXTRACT_MAX_UNZIPPED_BYTES`, and is deleted afterwards (INV-2).
- The run table counts files processed, intermediate files written, results rejected and files imported (SC-4).

## Boundaries

- Non-goal: fields beyond the project description; OCR.
- Non-goal: choosing between the Oscar and the extracted value; COA exposes both.
- Touch point: ILaaS — OpenAI-compatible endpoint the institution runs.

## References

- parent — _bmad-output/initiative-crisalid-oscar-adapter/initiative-crisalid-oscar-adapter.md, section Capabilities
- architecture — _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md, sections AD-6, AI and probabilistic boundaries, Explicitly deferred decisions

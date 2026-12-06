---
type: epic
title: "Oscar reading and refresh"
parent: initiative-crisalid-oscar-adapter
covers: [E02]
okrs: [SC-2, SC-3]
invariants: [INV-1, INV-2, INV-5, INV-6, INV-7, INV-8, INV-10]
sources:
  - _bmad-output/initiative-crisalid-oscar-adapter/initiative-crisalid-oscar-adapter.md
  - _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md
companions: []
after: [epic-target-model]
refined: false
risk: high
---

# Oscar reading and refresh

## Description

`coa refresh` loads the institution plugin named in configuration through the `coa.institutions` entry point, gives it a read-only SQLAlchemy model of the Oscar tables, fingerprints the target records it returns, and writes creations, updates, soft deletes and file version records to the target tables. A run lock and a run-table row wrap each run. A test-only stub plugin proves it end to end (spine AD-2, AD-3, AD-4, AD-5, AD-7, AD-8).

## Outcome

An institution IT developer gets reading, change detection and refresh for free, and Oscar creations, updates and hard deletes reach the intermediate database at the next scheduled refresh.

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Stories |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SC-2 | Configurable freshness | None | Creations, updates and deletions reach the intermediate database at the next refresh, at the interval the institution sets | Not set (brief) | Not set (brief) | Run table counts per `coa refresh` | Not sliced |
| SC-3 | Nothing institution-specific in the common code | None | Stub second institution plugin runs in CI; review finds no institution convention in `coa` | Not set (brief) | Not set (brief) | CI job on every change | Not sliced |

## Invariants

Bound by the initiative's INV-1, INV-2, INV-5, INV-6, INV-7, INV-8 and INV-10.

## Done when

- With the stub plugin against the fixture Oscar schema, a created, an updated and a deleted Oscar row each show as a creation, an update and a `deleted_at` row after `coa refresh`, and the run table counts them (SC-2, INV-7).
- A refresh whose deletions exceed `COA_MAX_DELETE_RATIO` fails without writing.
- A second concurrent `coa refresh` logs the skip and exits 0; a failed run exits non-zero.
- Every Oscar transaction is `READ ONLY` under a `SELECT`-only role, shown by a test (INV-1).
- The stub plugin installs as a separate package and loads by name without changes to `coa` (INV-6).

## Boundaries

- Non-goal: Paris 1 scope rules and mapping; epic-paris1-plugin owns them.
- Non-goal: LLM calls and extraction columns (INV-10).
- Touch point: stub plugin — handed to epic-paris1-plugin, which runs it in CI as a second institution.
- Touch point: read-only Oscar file access under `paths.document_oscar` — handed to epic-llm-extraction.

## References

- parent — _bmad-output/initiative-crisalid-oscar-adapter/initiative-crisalid-oscar-adapter.md, section Capabilities
- architecture — _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md, sections AD-2, AD-3, AD-4, AD-5, AD-7, AD-8, Design paradigm and boundaries

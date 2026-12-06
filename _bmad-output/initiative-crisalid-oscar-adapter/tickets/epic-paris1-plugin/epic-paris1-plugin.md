---
type: epic
title: "Paris 1 plugin and proof of no institution logic"
parent: initiative-crisalid-oscar-adapter
covers: [E03]
okrs: [SC-1, SC-2, SC-3]
invariants: [INV-1, INV-4, INV-5, INV-6, INV-8]
sources:
  - _bmad-output/initiative-crisalid-oscar-adapter/initiative-crisalid-oscar-adapter.md
  - _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md
companions: []
after: [epic-oscar-reading-and-refresh]
refined: false
risk: medium
---

# Paris 1 plugin and proof of no institution logic

## Description

`coa_paris1`, in `institutions/paris1/`, holds Paris 1's scope rules and Oscar-to-target mapping, including file version records with their document type. E02's stub plugin runs in CI beside it as a second institution (spine AD-2, AD-8, AD-9).

## Outcome

Paris 1's in-scope projects reach the intermediate database and, through CDB, the graph, and future Oscar institutions get a worked example to copy.

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Stories |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SC-1 | First institution's in-scope projects visible in the graph | No import path | Paris 1 in-scope projects visible in the graph through CDB | Not set (brief) | Not set (brief) | CDB import run against the Paris 1 intermediate database | Not sliced |
| SC-2 | Configurable freshness | None | Creations, updates and deletions reach the intermediate database at the next refresh, at the interval the institution sets | Not set (brief) | Not set (brief) | Run table counts per `coa refresh` | Not sliced |
| SC-3 | Nothing institution-specific in the common code | None | Stub second institution plugin runs in CI; review finds no institution convention in `coa` | Not set (brief) | Not set (brief) | CI job on every change | Not sliced |

## Invariants

Bound by the initiative's INV-1, INV-4, INV-5, INV-6 and INV-8.

## Done when

- `coa refresh` with `coa_paris1` against Paris 1's Oscar fills the target tables with its in-scope projects, persons, organisations, funding and file versions (SC-1).
- A scheduled refresh on the Paris 1 Oscar VM picks up a creation, an update and a hard delete made in Oscar (SC-2).
- CI runs `coa_paris1` and the stub plugin green, and a review finds no Paris 1 convention in `coa` (SC-3, INV-5).
- No Paris 1 data sits in the repository; tests use fixtures (INV-4).

## Boundaries

- Non-goal: plugins for other institutions.
- Non-goal: organisation matching; organisations pass through.
- Touch point: CDB import DAG — reads the Paris 1 intermediate database for SC-1; owner: CDB maintainers.

## References

- parent — _bmad-output/initiative-crisalid-oscar-adapter/initiative-crisalid-oscar-adapter.md, section Capabilities
- architecture — _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md, sections AD-2, AD-8, AD-9, Structural seed and operations
- intent — docs/intent.md, section References (Paris 1 Oscar mapping)

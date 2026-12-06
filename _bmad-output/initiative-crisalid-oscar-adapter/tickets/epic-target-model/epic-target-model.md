---
type: epic
title: "Target model"
parent: initiative-crisalid-oscar-adapter
covers: [E01]
okrs: [SC-1]
invariants: [INV-3, INV-4, INV-7, INV-8, INV-9]
sources:
  - _bmad-output/initiative-crisalid-oscar-adapter/initiative-crisalid-oscar-adapter.md
  - _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md
companions: []
after: []
refined: false
risk: high
---

# Target model

## Description

The repository gets its project scaffold and CI, and the intermediate database gets the `coa` schema: target tables, Pydantic record types, Alembic migrations, `coa_meta` with the model's semantic version, and a read-only role for CDB. The CDB maintainers agree the model, designed with the graph's project model in view (spine AD-1, AD-9, AD-10).

## Outcome

CDB maintainers get one versioned schema to read, the same for every institution, that their DAG can import from with little left to transform.

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Stories |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SC-1 | First institution's in-scope projects visible in the graph | No import path | Paris 1 in-scope projects visible in the graph through CDB | Not set (brief) | Not set (brief) | CDB import run against the Paris 1 intermediate database | Not sliced |

## Invariants

Bound by the initiative's INV-3, INV-4, INV-7, INV-8 and INV-9.

## Done when

- `alembic upgrade head` on an empty PostgreSQL 18 database creates the `coa` and `coa_internal` schemas, and `coa_meta` holds the model version (INV-9).
- Every target table carries `source_system`, `source_key` unique as a pair, `created_at`, `updated_at`, `deleted_at` and `fingerprint` (INV-7, INV-8).
- The CDB role can `SELECT` from the `coa` schema and nothing else (INV-3).
- The CDB maintainers have agreed the tables and columns, including the shape of passed-through organisations (SC-1).
- CI runs ruff, `mypy --strict` and pytest with testcontainers PostgreSQL green.

## Boundaries

- Non-goal: the description's extraction columns; epic-llm-extraction adds them.
- Non-goal: internal tables of other epics; each epic writes its own `coa_internal` migration.
- Non-goal: organisation matching.
- Touch point: CDB import DAG — reads the `coa` schema; owner: CDB maintainers.

## References

- parent — _bmad-output/initiative-crisalid-oscar-adapter/initiative-crisalid-oscar-adapter.md, section Capabilities
- architecture — _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md, sections AD-1, AD-9, AD-10, Consistency conventions, Structural seed and operations, Explicitly deferred decisions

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
  - _bmad-output/brief-crisalid-oscar-adapter/brief-crisalid-oscar-adapter.md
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

## Requirements

- **E01-REQ-01 — Package:** The repository shall install as `crisalid-oscar-adapter` with import name `coa`, in the spine's `src/` scaffold.
- **E01-REQ-02 — CI gate:** CI shall run ruff, `mypy --strict` and pytest with testcontainers PostgreSQL on every change.
- **E01-REQ-03 — Two schemas:** The intermediate database shall hold target tables in schema `coa` and internal tables in schema `coa_internal` (AD-10).
- **E01-REQ-04 — Entity set:** The target model shall define target tables for projects, persons, participations, organisations, organisation roles, fundings and file versions.
- **E01-REQ-05 — Bookkeeping:** Every target table shall carry `source_system`, `source_key`, `created_at`, `updated_at`, `deleted_at` and `fingerprint` (INV-7, INV-8).
- **E01-REQ-06 — Unique identity:** Each target table shall reject a second row with the same `(source_system, source_key)` pair (INV-8).
- **E01-REQ-07 — UTC dates:** The target model shall store every date as `timestamptz` in UTC.
- **E01-REQ-08 — Record types:** The target model shall provide one Pydantic record type per target table, named `<Entity>Record`.
- **E01-REQ-09 — Migrations:** WHEN `alembic upgrade head` runs on an empty PostgreSQL 16+ database, the migrations shall create both schemas and every target table (INV-9).
- **E01-REQ-10 — Model version:** WHEN migrations reach head, `coa_meta` shall hold the target model's semantic version (INV-9).
- **E01-REQ-11 — CDB grant:** The migrations shall grant the CDB role `SELECT` on schema `coa` and no other privilege (INV-3).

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
- brief — _bmad-output/brief-crisalid-oscar-adapter/brief-crisalid-oscar-adapter.md, section Open questions (OQ-1, OQ-2)
- graph model — https://www.esup-portail.org/wiki/spaces/ESUPCRISalid/pages/1676804099/Mod%C3%A9lisation+des+projets

## Notes

- Open question: Which target tables, columns and names align the model with the graph's project model (brief OQ-1, OQ-2)? Owner: epic tech design with the CDB maintainers.
- Open question: Which identifiers do passed-through organisations keep for matching in CDB or the graph? Owner: epic tech design with the CDB maintainers.
- Assumption: The institution creates the CDB role; COA migrations only grant it privileges, because role creation needs superuser.
- Assumption: `file_version` is a target table in schema `coa`, so its migration belongs to this epic (spine Core entities, AD-6).
- Decision (2026-12-06): Requirements committed with `refined: false`; an epic tech design with Winston settles tables, columns and organisation shape before slicing.

---
type: initiative
title: "Institutions' Oscar projects reach the CRISalid graph"
okrs: [SC-1, SC-2, SC-3, SC-4]
sources:
  - docs/intent.md
  - _bmad-output/brief-crisalid-oscar-adapter/brief-crisalid-oscar-adapter.md
  - _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md
companions:
  - _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md
risk: medium
---

# Institutions' Oscar projects reach the CRISalid graph

## Description

COA v1 ships the target model, the common code that reads Oscar and keeps the intermediate database current, the plugin framework for institution logic, LLM extraction of the project description from attached files, and Paris 1 as the first institution plugin. CDB then imports Paris 1's projects into the graph from the intermediate database alone ([brief](../brief-crisalid-oscar-adapter/brief-crisalid-oscar-adapter.md), [spine](../arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md)).

## Outcome

An institution IT developer writes only their Oscar-to-target transformation, and their in-scope projects reach the CRISalid graph through CDB, current at their chosen refresh interval.

## OKRs

The brief sets binary success criteria with no numeric bounds; IDs are kept verbatim from it.

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Children |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SC-1 | First institution's in-scope projects visible in the graph | No import path | Paris 1 in-scope projects visible in the graph through CDB | Not set (brief) | Not set (brief) | CDB import run against the Paris 1 intermediate database | E01, E03, E05 |
| SC-2 | Configurable freshness | None | Creations, updates and deletions reach the intermediate database at the next refresh, at the interval the institution sets | Not set (brief) | Not set (brief) | Run table counts per `coa refresh` (spine) | E02, E03 |
| SC-3 | Nothing institution-specific in the common code | None | Stub second institution plugin runs in CI; review finds no institution convention in `coa` | Not set (brief) | Not set (brief) | CI job on every change | E02, E03 |
| SC-4 | Scientific descriptions extracted | Oscar descriptions often empty or very short | Every in-scope project with a readable configured-type file gets a generated description, plus public and internal ones where its documents hold them, whatever its Oscar description | Not set (brief) | Not set (brief) | Run table counts per `coa extract generate` (spine) | E04 |

## Capabilities

IDs and handles are taken verbatim from the spine's Capability map.

| ID | Capability / Workstream | Owning Children | OKRs Moved |
| --- | --- | --- | --- |
| E01 | Target model: intermediate database schema, migrations, `coa_meta`, model aligned with the graph, with the CDB maintainers | epic-target-model | SC-1 |
| E02 | Oscar reading and refresh: read-only Oscar model, plugin interface and loader, Typer CLI, snapshot comparison, soft deletes, run locks, run table, test-only stub plugin | epic-oscar-reading-and-refresh | SC-2, SC-3 |
| E03 | Paris 1 and proof of no institution logic: Paris 1 plugin, stub second institution run in CI | epic-paris1-plugin | SC-1, SC-2, SC-3 |
| E04 | LLM extraction: `coa extract generate` for the project description in three variants (public, internal, generated), each per language, written to the target tables without human review | epic-llm-extraction | SC-4 |
| E05 | Acceptance fixes: structure role names, principal investigators as funding requesters, people from activities only, versioned anonymised target-model document, Paris 1 internal calls for projects in scope; model 0.3.0 | epic-acceptance-fixes | SC-1 |

## Invariants

- **INV-1 — Oscar read only:** COA shall read the Oscar database through a `SELECT`-only role in `READ ONLY` transactions and never write to it (intent, AD-7).
- **INV-2 — Oscar unchanged:** COA shall change nothing in Oscar's code, schema or document directory (intent, AD-7).
- **INV-3 — One exposed surface:** CDB and CRISalid shall read only the `coa` schema of the intermediate database, never Oscar (intent, AD-1).
- **INV-4 — Code, not data:** The repository shall hold code only, never institution data or secrets (brief, spine Consistency conventions).
- **INV-5 — Generic common code:** The common code shall hold no convention of any single institution (SC-3, AD-2).
- **INV-6 — Private logic without fork:** An institution plugin shall load through the `coa.institutions` entry point, installed beside COA without forking it (intent, AD-2).
- **INV-7 — Soft deletes:** COA shall never remove a row from a target table; a deletion sets `deleted_at` (AD-4).
- **INV-8 — Stable identity:** Every target record shall carry a `(source_system, source_key)` pair, unique per table and derived deterministically from Oscar ids (AD-9).
- **INV-9 — Versioned contract:** Only COA Alembic migrations shall change the `coa` schema; from 1.0.0 a breaking change requires a major version bump, and below 1.0.0 a minor one (AD-10).
- **INV-10 — Refresh never waits on the LLM:** `coa refresh` shall never call ILaaS or write extraction columns (AD-6).

## Done when

- CDB imports Paris 1's in-scope projects from the intermediate database into the graph, reading nothing else (SC-1, INV-3).
- A creation, an update and a hard delete in Paris 1's Oscar each appear in the intermediate database after the next scheduled `coa refresh`, and the run table counts them (SC-2, INV-7).
- CI runs lint, `mypy --strict`, the tests and a stub second institution plugin green on every change (SC-3, INV-5).
- For a Paris 1 project with a configured-type attached file, the generated description, and the public and internal ones its documents hold, are in the target table after `coa extract generate`, whatever its Oscar description (SC-4).

## Boundaries

- Non-goal: loading data into the graph; CDB does it (intent).
- Non-goal: organisation matching; COA passes organisations through for CDB or the graph to match (brief).
- Non-goal: implementations for institutions other than Paris 1 in v1 (brief).
- Non-goal: extraction of fields beyond the project description, and OCR, in v1 (spine AD-6).
- Non-goal: a scheduler, service, API or message queue inside COA (spine AD-5).
- Touch point: CDB import DAG — reads the `coa` schema; owner: CDB maintainers, external; E01 agrees the model with them.
- Touch point: ILaaS — OpenAI-compatible LLM endpoint the institution runs; used by E04.
- Touch point: Oscar database and document directory `paths.document_oscar` — read only; used by E02, E03, E04.

## References

- brief — _bmad-output/brief-crisalid-oscar-adapter/brief-crisalid-oscar-adapter.md, sections Success criteria, Scope
- architecture — _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md, sections Invariants and decisions, Capability map, Explicitly deferred decisions
- intent — docs/intent.md, section Constraints

## Notes

- Decision (2026-12-19): Below 1.0.0 a breaking change bumps the minor version; INV-9 and spine AD-10 follow E05 AD-52, and the model moves to 0.3.0.

- Assumption: SC-4 is measured on file versions of the types in `COA_EXTRACT_DOCUMENT_TYPES` (Paris 1: type 25), after `coa extract generate`.
- Parked: fields beyond the project description (brief OQ-5), after v1.
- Decision (2026-12-18): The initiative acceptance test (docs/initiative-1-acceptance.md) raised three findings; a new epic E05 fixes them rather than reopening the done E01 and E03.

---
title: "crisalid-oscar-adapter — Product Brief"
template: brief
label: "Product Brief"
version: 1.6.0
status: final
created: "2026-12-05"
updated: "2026-12-16"
sources:
  - docs/intent.md
---

# crisalid-oscar-adapter — Product Brief

## Executive summary

crisalid-oscar-adapter (COA) exposes an institution's Oscar research project data, in a published target model, for import into the CRISalid knowledge graph. The target model is the project data model that the import DAG in crisalid-directory-bridge (CDB) reads, whatever the source system (any Oscar instance or another project database). COA provides the tools to convert an institution's Oscar data into that model. Each institution runs COA on its own infrastructure: COA reads Oscar without ever writing to it and fills the institution's intermediate database, which is the only thing CDB reads.

Institutions use Oscar too differently for a mapping file to work. COA therefore splits the work: the common code (reading Oscar, writing the intermediate database, detecting creations, updates and deletions, refreshing, and LLM extraction of missing fields such as scientific descriptions) is written once. Each institution's IT developer writes only their own transformation, as code, public or private, and runs the adapter in-house at the refresh interval they choose.

v1 delivers that framework, proven by one first institution implementation. Organisations are passed through for CDB or the graph to match. v1 succeeds when that institution's projects in scope are visible in the graph, stay current at the configured interval, and have their scientific descriptions extracted from attached files, while the common code holds nothing specific to any institution.

## Problem

Institutions running Oscar want their research project data (projects, activities, people, partner organisations, funding, attached contracts) in the CRISalid knowledge graph. Today there is no shared way to get it there:

- Oscar's schema is internal, and institutions use it in very different ways: what counts as a project or an activity, typologies, granularity, and how fields are named and used. A single mapping cannot cover all of them.
- The import DAG in [crisalid-directory-bridge](https://github.com/CRISalid-esr/crisalid-directory-bridge) (CDB) must not depend on Oscar's schema or on one institution's conventions. It must also never reach the primary Oscar database.
- Some fields the graph needs are missing from Oscar's structured data and are only found in attached files.

Without COA, each institution would write a one-off export, and CDB would need per-institution code.

## Solution

A public repository that covers everything upstream of the CDB DAG for Oscar sources:

1. **The target model, defined in this repository:** the project data model CDB requires as input, the same for every source system. Each institution fills its own intermediate database in this model. The model is designed with the graph's project model in view, so CDB has little left to transform.
2. **Common code:** reusable building blocks to read Oscar (read only), write the intermediate database, detect creations, updates and deletions, and run frequent refreshes.
3. **A framework for institution logic:** each institution writes its own Oscar-to-target transformation as code, not configuration. It can publish that code in the repository or keep it private, without forking.
4. **LLM extraction:** where required fields are missing or too thin, the attached files are sent to an LLM through ILaaS (OpenAI-compatible API) to extract them. The main target is the scientific description fields, which are often empty or very short in Oscar. ILaaS is run by the institution, so file confidentiality is not a COA concern.

```mermaid
flowchart LR
  O[(Oscar DB<br/>read only)] --> C[COA common code]
  F[Attached files] --> L[LLM extraction<br/>via ILaaS] --> C
  I[Institution logic<br/>public or private] --- C
  C --> T[(Intermediate DB<br/>target model)]
  T --> D[CDB DAG] --> G[(CRISalid graph)]
```

Each institution's intermediate database is the only thing exposed to CDB and CRISalid. Technical choices are left to the architecture spine.

## What makes it different

The decision to build is made. This section records why this approach beats the alternatives:

- **CDB reads Oscar directly:** rejected. CDB would be coupled to Oscar's internal schema, and the primary Oscar database would be exposed.
- **A shared mapping file:** rejected. Institutions use Oscar too differently for configuration to express their logic.
- **One-off exports per institution:** rejected. Each one would reinvent reading, change detection and refresh, and each would hand CDB a different format.

The edge is the split: what every Oscar institution shares (Oscar reading, writing to the target model, refresh, LLM extraction) is written once, and what differs (meaning, typologies, granularity) stays in each institution's own code.

## Who it serves

- **Institution IT developer (primary):** writes and maintains their institution's Oscar-to-target transformation, and deploys and runs the adapter on their own infrastructure. They know their Oscar usage. They want to write only the institution-specific logic and get reading, change detection, refresh and LLM extraction for free.
- **CDB maintainers (secondary):** consume the intermediate database. They want one stable, versioned model, whatever the institution.
- **Future Oscar institutions (tertiary):** read the first implementation as a worked example before writing their own.

## Success criteria

- **SC-1 — First institution in the graph:** the first institution's projects in scope are visible in the CRISalid graph, through CDB. That institution's business rules, in its own logic, define the subset.
- **SC-2 — Configurable freshness:** each institution sets its own refresh interval. Creations, updates and deletions in Oscar all reach the intermediate database at the next refresh. The brief sets no global target.
- **SC-3 — Nothing institution-specific in the common code:** the common code holds no conventions of any one institution. A reviewer, or a stub second institution, can show this.
- **SC-4 — Scientific descriptions extracted:** for every project in scope, LLM extraction extracts the scientific description whenever an attached file holds one, whatever the Oscar description, which is often empty or very short.

## Scope

**v1 delivers:**

- the target model, defined in this repository;
- the common code: Oscar reading, intermediate database writing, detection of creations, updates and deletions, refresh;
- the framework for institution logic;
- one first institution implementation (Paris 1), as a worked example;
- LLM extraction of missing fields from attached files, starting with scientific descriptions;
- organisations passed through as they are. Matching against organisations already in the graph is left to CDB or the graph.

**Deployment:** each institution runs the adapter on its own infrastructure. Its data stays in its own Oscar and intermediate databases; the repository holds only code.

**Out of v1:** other institutions' implementations; organisation matching.

**Out of scope (from the intent):** loading data into the graph (CDB's job); any change to Oscar or write to its database.

## Vision

Other Oscar institutions in the CRISalid community take the first implementation as a starting point, write their own logic, and some publish it back to the repository. Through the target model, CDB keeps a single import path for project data, whatever the institution and whatever the source: any Oscar instance or another project database.

## Open questions

| # | Question | Owner | Settle before |
|---|---|---|---|
| OQ-1 | How close can the target model get to the graph format, and which transformations stay in CDB? | Architecture spine, with CDB maintainers | Target model design |
| OQ-2 | What does the target model contain, and how is it versioned? | Architecture spine, with CDB maintainers | Target model design |
| OQ-3 | How does an institution plug in its logic, and how does private logic coexist with the public repository? | Architecture spine | Framework design |
| OQ-4 | How are changes and deletions detected, and what is the shortest refresh interval the design supports? | Architecture spine | Common code design |
| OQ-5 | Beyond scientific descriptions, which fields justify LLM extraction, and from which attached files (by document type)? | Institution IT developer | First institution implementation |
| OQ-6 | How are cost, reliability and traceability of LLM-produced values handled? Must every extracted value be traceable to its source file in v1? | Architecture spine | LLM extraction design |
| OQ-7 | How is LLM work kept compatible with frequent refreshes (no reprocessing of unchanged files)? | Architecture spine | LLM extraction design |

## References

- [Intent](../../docs/intent.md): purpose, constraints, and links to the graph project model, an example Oscar mapping, the organisation-merge notes, and Oscar's source.

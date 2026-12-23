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
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md
  - "https://www.esup-portail.org/wiki/spaces/ESUPCRISalid/pages/1814593557/Ajout+des+donn%C3%A9es+OSCAR+Paris+1+dans+IKG+-+Projects+contributions+fundings"
companions:
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/paris1-mapping.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/arch-epic-paris1-plugin/arch-epic-paris1-plugin.md
after: [epic-oscar-reading-and-refresh]
refined: true
risk: medium
status: done
---

# Paris 1 plugin and proof of no institution logic

## Description

`coa_paris1`, in `institutions/paris1/`, holds Paris 1's scope rules and Oscar-to-target mapping, including file version records with their document type. E02's stub plugin runs in CI beside it as a second institution (spine AD-2, AD-8, AD-9). The mapping follows the Paris 1 mapping wiki, amended by the decisions in Notes; its tables are in [paris1-mapping.md](paris1-mapping.md).

## Outcome

Paris 1's in-scope projects reach the intermediate database and, through CDB, the graph, and future Oscar institutions get a worked example to copy.

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Stories |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SC-1 | First institution's in-scope projects visible in the graph | No import path | Paris 1 in-scope projects visible in the graph through CDB | Not set (brief) | Not set (brief) | CDB import run against the Paris 1 intermediate database | 3.2 |
| SC-2 | Configurable freshness | None | Creations, updates and deletions reach the intermediate database at the next refresh, at the interval the institution sets | Not set (brief) | Not set (brief) | Run table counts per `coa refresh` | 3.2 |
| SC-3 | Nothing institution-specific in the common code | None | Stub second institution plugin runs in CI; review finds no institution convention in `coa` | Not set (brief) | Not set (brief) | CI job on every change | 3.1 |

## Invariants

Bound by the initiative's INV-1, INV-4, INV-5, INV-6 and INV-8.

## Requirements

- **E03-REQ-01 — Plugin package:** `coa_paris1` shall install from `institutions/paris1/` as its own package and register as `paris1` in the `coa.institutions` entry-point group (AD-2, INV-6).
- **E03-REQ-02 — Activity type scope:** `coa_paris1` shall take only activities whose type is "subvention" or a descendant of it in the `activitytype` tree (wiki).
- **E03-REQ-03 — Status scope:** `coa_paris1` shall take only activities whose status is one of the 14 statuses of the companion's status table (wiki, tech design AD-29).
- **E03-REQ-04 — No project:** `coa_paris1` shall leave out activities that belong to no Oscar project (wiki).
- **E03-REQ-05 — Projects:** `coa_paris1` shall return one project record per Oscar project with an in-scope activity, its name from `label` and its acronym when not empty (wiki).
- **E03-REQ-06 — Project status:** `coa_paris1` shall give a project the highest status its in-scope activities map to, in the order the companion sets (wiki).
- **E03-REQ-07 — Project dates:** `coa_paris1` shall give a project the earliest start date and the latest end date of its in-scope activities.
- **E03-REQ-08 — Fundings:** `coa_paris1` shall return one funding record per in-scope activity, with the companion's funding status and the Oscar status label (wiki).
- **E03-REQ-09 — Funding dates:** `coa_paris1` shall set a funding's start and end dates only for activity statuses 101, 106, 109, 110, 200, 201 and 275 (wiki).
- **E03-REQ-10 — Funding amount:** `coa_paris1` shall set a funding's amount from `activity.amount` and its currency from the activity's currency (wiki).
- **E03-REQ-11 — Funding identifier:** `coa_paris1` shall give a funding `activity.oscarnum` as its only identifier, of type `local`.
- **E03-REQ-12 — Work packages:** `coa_paris1` shall return one `work_package` project record per work package of an in-scope activity, under the activity's project (wiki).
- **E03-REQ-13 — Person roles:** `coa_paris1` shall map person roles by the companion's person role table and leave out every other role (wiki).
- **E03-REQ-14 — Merged participations:** `coa_paris1` shall merge a person's participations in one project and role across activities, keeping the earliest start and latest end (wiki).
- **E03-REQ-15 — Work package participations:** `coa_paris1` shall return one participation per work package person, with the person's activity role and `duration` as planned hours (wiki).
- **E03-REQ-16 — Persons:** `coa_paris1` shall return one person record per person it references, with `ladaplogin` as a `local` identifier when present.
- **E03-REQ-17 — Organisation roles:** `coa_paris1` shall map activity organisation roles by the companion's organisation role table, each carrying the activity's funding key (wiki, E01 cross-row rules).
- **E03-REQ-18 — Project-level roles:** `coa_paris1` shall leave out organisation roles linked to a project rather than an activity.
- **E03-REQ-19 — Organisations:** `coa_paris1` shall return one organisation record per organisation it references, with its parent and the companion's identifiers.
- **E03-REQ-20 — Disciplines:** `coa_paris1` shall turn activity and project disciplines into `erc` subjects, splitting code and label from the Oscar label (wiki).
- **E03-REQ-21 — File versions:** `coa_paris1` shall return one file version record per local file of an in-scope activity, of any document type (AD-6).
- **E03-REQ-22 — Confidential files:** `coa_paris1` shall set a file version's `confidential` from `contractdocument.private`.
- **E03-REQ-23 — Read model extension:** `coa.oscar` and the fixture Oscar schema shall map the further tables and columns `coa_paris1` reads (E02 AD-23).
- **E03-REQ-24 — Two plugins in CI:** CI shall install `coa_paris1` and the stub plugin and run `coa refresh` with each against the fixture Oscar schema on every change (SC-3).

## Done when

- `coa refresh` with `coa_paris1` against a local copy of Paris 1's Oscar fills the target tables with its in-scope projects, persons, organisations, funding and file versions (SC-1).
- Against a local copy of Paris 1's Oscar, a later refresh picks up a creation, an update and a hard delete made in Oscar (SC-2).
- The run row of the first full Paris 1 refresh gives its duration, and the spine records twice that duration as the shortest refresh interval.
- CI runs `coa_paris1` and the stub plugin green, and a review finds no Paris 1 convention in `coa` (SC-3, INV-5).
- No Paris 1 data sits in the repository; tests use synthetic fixtures (INV-4).

## Boundaries

- Non-goal: plugins for other institutions.
- Non-goal: organisation matching; organisations pass through.
- Non-goal: keywords, calls for funding and call axes, and funding numbers beyond the Oscar number.
- Touch point: CDB import DAG — reads the Paris 1 intermediate database for SC-1; owner: CDB maintainers.

## References

- parent — _bmad-output/initiative-crisalid-oscar-adapter/initiative-crisalid-oscar-adapter.md, section Capabilities
- architecture — _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md, sections AD-2, AD-6, AD-8, AD-9, Structural seed and operations, Open questions
- architecture — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md, sections Codebase grounding, Story seam contracts (cross-row rules, indicative Paris 1 identifier mapping)
- architecture — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md, sections AD-20, AD-21, AD-23, Spine impact and deferred (hand-offs to E03)
- mapping — Paris 1 mapping wiki, "Ajout des données OSCAR Paris 1 dans IKG", updated 2026-12-11
- companion — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/paris1-mapping.md, status, role, identifier and key tables
- architecture — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/arch-epic-paris1-plugin/arch-epic-paris1-plugin.md, sections Story seam contracts, Invariants and decisions (AD-28 to AD-37)

## Notes

- Decision (2026-12-15): The plugin finds the "subvention" root type by the label in setting `COA_PARIS1_ROOT_ACTIVITY_TYPE`, default `Subvention` (tech design AD-29).
- Decision (2026-12-15): The plugin maps the Oscar currency label to an ISO 4217 code with a fixed table. An unmapped currency leaves amount and currency null (tech design AD-33).
- Decision (2026-12-15): A merged participation never carries a `funding_key` (tech design AD-31).
- Decision (2026-12-15): Project-level person roles (`projectmember`) are kept and merged with activity roles; the project-level exclusion covers organisation roles only (tech design AD-31).
- Decision (2026-12-15): Project and funding dates come from `activity.datestart` and `activity.dateend`; the wiki's `activitydate` milestones are not read.
- Decision (2026-12-15): Activities without an Oscar project are out of scope, as the wiki says. This supersedes the E02 tech design hand-off that built a project per such activity.
- Decision (2026-12-15): Every local file of an in-scope activity becomes a file version, whatever its document type.
- Decision (2026-12-15): Project dates are the earliest start and latest end across its in-scope activities. The funding amount is `activity.amount` as stored: requested before the award, granted after.
- Decision (2026-12-15): Participations and organisation roles come from activities in every in-scope status, not only funded ones.
- Decision (2026-12-15): Persons without `ladaplogin` are kept, keyed by their Oscar id; the wiki's limit to the Paris 1 LDAP population is dropped.
- Decision (2026-12-15): "Composante de gestion" (80 Paris 1 activity links) and "Tutelle gestionnaire" (unused) both map to `managing_institution`.
- Decision (2026-12-15): The only funding identifier is `activity.oscarnum`. The `activity.numbers` keys, `codeeotp` and `centaurenumconvention` are left out.
- Decision (2026-12-15): Organisation roles linked to a project rather than an activity (9 Paris 1 links) are left out.
- Decision (2026-12-15): Two stories in one lane. Story 1 holds the package, scope, projects, fundings, file versions and CI; story 2 holds work packages, participations, organisation roles, persons and organisations. File versions sit in story 1, beside fundings, since both hang off activities.
- Decision (2026-12-15): The real-data checks (first full refresh, change pickup, refresh duration) fold into story 2, not a separate story.
- Decision (2026-12-15): The real-data checks run against a local copy of Paris 1's Oscar, not on the Paris 1 Oscar VM. Production deployment on the VM is outside this epic.
- Decision (2026-12-15): Epic 4 waits on story 3.2, because its SC-4 check needs type 25 files from a real Paris 1 refresh.
- Decision (2026-12-18): Superseded by epic E05 after the initiative acceptance test: `projectmember` links are no longer read, work package participations lose their funding key, principal investigators also get `requester` participations on their fundings, and the two structure roles become `host_structure` and `managing_structure`.
- Decision (2026-12-23): Superseded by epic E05, story 5.3: the type scope of E03-REQ-02 accepts several roots, by default "Subventions" and "Appels à projets internes", set by `COA_PARIS1_ROOT_ACTIVITY_TYPES`.

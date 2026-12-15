---
id: 2
type: story
title: "Paris 1 people and organisations reach the target tables, and Paris 1 runs for real"
parent: epic-paris1-plugin
covers: [E03-REQ-12, E03-REQ-13, E03-REQ-14, E03-REQ-15, E03-REQ-16, E03-REQ-17, E03-REQ-18, E03-REQ-19, E03-REQ-23]
okrs: [SC-1, SC-2]
invariants: [INV-1, INV-4, INV-5, INV-8]
context: [_bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/arch-epic-paris1-plugin/arch-epic-paris1-plugin.md, _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/paris1-mapping.md, _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md]
after: [1]
refined: true
hitl: true
risk: high
---

# Paris 1 people and organisations reach the target tables, and Paris 1 runs for real

## Description

On story 3.1's plugin, `coa_paris1` adds work packages, participations and organisation roles, plus the persons and organisations they reference. A person then runs full refreshes against a local copy of Paris 1's Oscar, makes a creation, an update and a delete in Oscar, and records twice the measured refresh duration in the spine.

## Requirements

- **E03-REQ-23 — Read model:** `coa.oscar` shall map `organization.tvaintra`, `duns` and `ldapsupanncodeentite` as nullable `String(255)`.
- **E03-REQ-23 — Fixture schema:** The fixture Oscar schema shall declare the same three columns as nullable `varchar(255)`.
- **E03-REQ-12 — Work packages:** `coa_paris1` shall return one `work_package` project record per work package of an in-scope activity, keyed `oscar:workpackage:<id>`.
- **E03-REQ-12 — Work package parent:** `coa_paris1` shall set a work package's `parent_key` to the key of its activity's project.
- **E03-REQ-13 — Person roles:** `coa_paris1` shall map person roles by the companion's person role table.
- **E03-REQ-13 — Other roles:** `coa_paris1` shall leave out every person role link whose role is not in the companion's table.
- **E03-REQ-14 — Merged participations:** `coa_paris1` shall return one participation per project, person and mapped role across in-scope activity links and project member links.
- **AD-30 — Merged key:** `coa_paris1` shall key a merged participation `oscar:participation:<project.id>:<person.id>:<role>`.
- **AD-31 — No funding key:** `coa_paris1` shall leave `funding_key` null on every merged participation.
- **E03-REQ-14 — Merged dates:** `coa_paris1` shall set a merged participation's dates to the earliest start and latest end of its links, as calendar days in `COA_OSCAR_TIMEZONE`.
- **E03-REQ-14 — Open-ended link:** IF one merged link has a null start or end, THEN `coa_paris1` shall set that date of the participation to null.
- **E03-REQ-15 — Work package participations:** `coa_paris1` shall return one participation per work package person, keyed `oscar:workpackageperson:<id>`.
- **E03-REQ-15 — Work package funding:** `coa_paris1` shall set a work package participation's `funding_key` to the key of its activity.
- **E03-REQ-15 — Planned hours:** `coa_paris1` shall set `planned_hours` from `workpackageperson.duration`.
- **AD-31 — Work package role:** `coa_paris1` shall give a work package participation the person's mapped role on the activity, first in the order `principal_investigator`, `project_manager`, `project_member`.
- **AD-31 — No role on activity:** IF the person has no mapped role on the work package's activity, THEN `coa_paris1` shall leave that work package participation out.
- **E03-REQ-16 — Persons:** `coa_paris1` shall return one person record, keyed `oscar:person:<id>`, for each person a returned participation references.
- **E03-REQ-16 — Person identifier:** `coa_paris1` shall give a person `ladaplogin` as a `local` identifier when it is not empty.
- **E03-REQ-17 — Organisation roles:** `coa_paris1` shall map each `activityorganization` link of an in-scope activity by the companion's organisation role table.
- **E03-REQ-17 — Other organisation roles:** `coa_paris1` shall leave out every organisation link whose role is not in the companion's table.
- **AD-30 — Role key:** `coa_paris1` shall key an organisation role `oscar:activityorganization:<id>`.
- **E03-REQ-17 — Role project:** `coa_paris1` shall set an organisation role's `project_key` to the key of its activity's project.
- **E03-REQ-17 — Role funding:** `coa_paris1` shall set an organisation role's `funding_key` to the key of its activity.
- **Role dates:** `coa_paris1` shall set an organisation role's dates from the link's dates, as calendar days in `COA_OSCAR_TIMEZONE`.
- **E03-REQ-18 — Project-level roles:** `coa_paris1` shall read no `projectpartner` link.
- **E03-REQ-19 — Organisations:** `coa_paris1` shall return one organisation record, keyed `oscar:organization:<id>`, for each organisation a returned role references.
- **AD-32 — Parent chain:** `coa_paris1` shall also return every ancestor of a returned organisation through `parent_id`.
- **AD-32 — Parent cycle:** IF an organisation's parent chain repeats an organisation, THEN `coa_paris1` shall set `parent_key` to null on the cycle's lowest Oscar id.
- **AD-32 — Cycle log:** WHEN `coa_paris1` breaks a parent cycle, `coa_paris1` shall log the key of the organisation it changed.
- **E03-REQ-19 — Organisation identifiers:** `coa_paris1` shall give an organisation the identifiers of the companion's identifier table.
- **AD-37 — Legacy deletes:** `coa_paris1` shall ignore link, work package and work package person rows with `status` 0.
- **AD-37 — Null links:** `coa_paris1` shall ignore a link row whose person, organisation, activity, project, work package or role is null.
- **AD-37 — No status filter on entities:** `coa_paris1` shall apply no `status` 0 filter to activities, persons or organisations.
- **AD-21 — Snapshot closed:** `coa_paris1` shall return a snapshot in which every `*_key` and `parent_key` names a record of the snapshot.
- **SC-1 — Real data refresh:** WHEN a person runs `coa refresh` with `paris1` against a local copy of Paris 1's Oscar, the run shall end `succeeded`.
- **SC-2 — Changes picked up:** WHEN a person creates, updates and deletes an in-scope record in that Oscar copy, the next `coa refresh` shall count each change.
- **Refresh interval:** The person shall record in the spine's Operational envelope twice the duration of the first full Paris 1 refresh.

## Invariants & Boundaries

- Binding invariants: `INV-1` (Oscar read only), `INV-4` (code, not data), `INV-5` (generic common code), `INV-8` (stable identity)
- Must not change: story 3.1's projects, fundings and file versions, and the stub plugin's records.
- Must not change: the target schema and `TARGET_MODEL_VERSION`.
- Neither COA nor the build agent writes to Oscar. The person makes the SC-2 changes through Oscar itself.
- Nothing from the real Oscar copy enters the repository: no rows, counts, logs or connection details. Only the refresh interval enters the spine.
- Out of this story: production deployment and scheduling on the Paris 1 Oscar VM (epic Decision, 2026-12-15); the CDB import (epic Boundaries).

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E03-REQ-23 | Fixture schema and `coa.oscar` | The three columns read back; schema drift test passes | Unit test |
| E03-REQ-12 | Activity with two work packages, one `status` 0 | One `work_package` record under the activity's project | Unit test |
| E03-REQ-13, -14, AD-31 | A person with the same mapped role on two activities and on the project, different dates; an unmapped role | One participation, no `funding_key`, earliest start, latest end; no record for the unmapped role | Unit test |
| E03-REQ-14 | One merged link with a null end | The participation's end date is null | Unit test |
| E03-REQ-15, AD-31 | Work package persons: one with two mapped roles on the activity, one with none | One participation with `principal_investigator` and planned hours; none for the second | Unit test |
| E03-REQ-16 | Persons with and without `ladaplogin`; a person in no returned participation | Two person records, one with a `local` identifier; the third absent | Unit test |
| E03-REQ-17, -18 | Activity links "Financeur" and "Composante de gestion"; an unmapped role; a `projectpartner` link | Roles `funder` and `managing_institution` with project and funding keys; nothing else | Unit test |
| E03-REQ-19, AD-32 | Organisation with a grandparent; two organisations parenting each other | Grandparent returned; the lower id of the cycle has null `parent_key`; one log line names it | Unit test |
| AD-37 | Link rows with a null person or `status` 0 | Rows left out; refresh succeeds | Unit test |
| AD-21, INV-8 | End-to-end refresh with `paris1`, run twice | First run `succeeded`; second counts zero changes | End-to-end CLI test |
| SC-1 | Person runs a full refresh against the local Paris 1 Oscar copy | Run row `succeeded` with counts for every target table | Manual, person |
| SC-2 | Person creates, updates and deletes an in-scope record in Oscar, then refreshes | Run row per-table `counts` show at least one created, one updated and one deleted record in the tables the changes touch | Manual, person |
| Refresh interval | First full run's duration | Spine Operational envelope gives twice that duration; spine open question closed | Review |

Verify: against a local copy of Paris 1's Oscar, the person's first `coa refresh` with `paris1` ends `succeeded`, and after one creation, update and delete in Oscar the next run row counts each of them.

## References

- parent — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/epic-paris1-plugin.md, sections Requirements, Done when, Notes
- mapping — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/paris1-mapping.md, sections Person roles, Organisation roles, Identifiers, Keys
- architecture — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/arch-epic-paris1-plugin/arch-epic-paris1-plugin.md, sections Story seam contracts, Component and state flows, AD-30, AD-31, AD-32, AD-37, Spine impact and deferred
- architecture — _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md, sections Operational envelope, Open questions

## Notes

- Decision (2026-12-15): Risk high: wrong participations or organisation roles put false contributions in the graph, and a dangling key fails the whole refresh. Check beyond the criteria: on the first real refresh, compare person and organisation counts with a read-only count of referenced rows in the Oscar copy, kept out of the repository.

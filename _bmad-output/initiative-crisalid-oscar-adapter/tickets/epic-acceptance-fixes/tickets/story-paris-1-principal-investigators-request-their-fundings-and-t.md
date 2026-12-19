---
id: 2
type: story
title: "Paris 1 principal investigators request their fundings, and the target-model document matches the data"
parent: epic-acceptance-fixes
covers: [E05-REQ-06, E05-REQ-07, E05-REQ-08, E05-REQ-09, E05-REQ-10, E05-REQ-11, E05-REQ-12]
okrs: [SC-1]
invariants: [INV-4, INV-7, INV-8]
context: [_bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-acceptance-fixes/epic-acceptance-fixes.md, _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-acceptance-fixes/arch-epic-acceptance-fixes/arch-epic-acceptance-fixes.md, _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/arch-epic-paris1-plugin/arch-epic-paris1-plugin.md, _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/paris1-mapping.md, institutions/paris1/src/coa_paris1/plugin.py, tests/institutions/paris1/test_mapping.py, tests/institutions/paris1/test_refresh.py, tests/institutions/paris1/paris1_rows.sql, docs/coa-target-model.md, docs/initiative-1-acceptance.md]
after: [1]
refined: true
hitl: true
risk: high
---

# Paris 1 principal investigators request their fundings, and the target-model document matches the data

## Description

`coa_paris1` builds participations from activity person links only, and links each principal investigator to the activity's funding through a `requester` participation; no other participation names a funding. The target-model document moves to 0.3.0 and is committed. A person does three steps on a local copy of Paris 1's Oscar: counts the participations that come only from `projectmember` before the re-run, runs the acceptance refresh (with the one-run raised delete guard if it stops), and checks the document holds no real data.

## Requirements

- **E05-REQ-06 — Requester per investigator:** WHEN an in-scope activity has a live `principal_investigator` link, `coa_paris1` shall return a `requester` participation for that activity and person.
- **AD-49 — Requester key:** `coa_paris1` shall key each requester participation `oscar:participation:<project.id>:<person.id>:requester:<activity.id>`.
- **E05-REQ-06 — Requester funding:** `coa_paris1` shall set each requester participation's `funding_key` to `oscar:activity:<activity.id>`.
- **E05-REQ-06 — Requester project:** `coa_paris1` shall set each requester participation's `project_key` to `oscar:project:<activity.project_id>`.
- **AD-49 — No dates:** `coa_paris1` shall leave `start_date`, `end_date` and `planned_hours` null on every requester participation.
- **AD-49 — Requester label:** `coa_paris1` shall set a requester participation's `source_role_label` to the Oscar role label of its link.
- **E05-REQ-07 — Several requesters:** WHEN an in-scope activity has several principal investigators, `coa_paris1` shall return one requester participation for each of them.
- **AD-49 — Repeated links:** WHEN one person holds several live principal investigator links on one activity, `coa_paris1` shall return one requester participation for them.
- **AD-49 — One per activity:** WHEN one person is principal investigator on two in-scope activities of one project, `coa_paris1` shall return two requester participations.
- **E05-REQ-08 — Investigator kept:** `coa_paris1` shall return each principal investigator's project-level `principal_investigator` participation beside their requester participations, under its unchanged key.
- **E05-REQ-09 — Activity links only:** `coa_paris1` shall build every participation from live mapped `activityperson` links of in-scope activities.
- **E05-REQ-09 — No project members:** `coa_paris1` shall read no `projectmember` row.
- **E05-REQ-10 — Project-level funding key:** `coa_paris1` shall leave `funding_key` null on every project-level participation.
- **E05-REQ-10 — Work package funding key:** `coa_paris1` shall leave `funding_key` null on every work package participation.
- **INV-7 — Lost participations:** WHEN a stored participation came only from `projectmember` links, the next `coa refresh` shall soft-delete it.
- **AD-53 — Count before the re-run:** Before the acceptance re-run, the developer shall count the participations on the local copy that come only from `projectmember` links.
- **AD-53 — Guard check:** IF the local copy's first refresh fails on the `participation` delete guard, THEN the developer shall check each deleted participation's project is in scope.
- **AD-53 — One raised run:** WHEN that check passes, the developer shall run `coa refresh` once with a raised `COA_MAX_DELETE_RATIO`.
- **AD-53 — Guard restored:** WHEN the raised run ends, the developer shall restore `COA_MAX_DELETE_RATIO` to its previous value.
- **E05-REQ-11 — Versioned document:** The repository shall hold `docs/coa-target-model.md`, titled for model version `0.3.0`.
- **E05-REQ-11 — Anonymised:** `docs/coa-target-model.md` shall hold no real Paris 1 name, key, identifier, amount or text.
- **E05-REQ-12 — Funding dates:** The document's diagram shall show `start_date` and `end_date` on the `funding` entity.
- **E05-REQ-12 — Every participation:** The document's participation table shall list every participation of the example project, its requester participations included.
- **AD-50 — Funding link:** The document shall name `requester` participations as the only participations that carry a `funding_key`, in the diagram and in the graph-conversion points.
- **E05-REQ-01 — Renamed roles:** The document shall list the 0.3.0 role vocabularies and use `host_structure` and `managing_structure` in its examples.
- **(SC-1) — Acceptance re-run:** WHEN the refresh on the local copy succeeds, a person shall find two requester participations for an activity with two principal investigators.

## Invariants & Boundaries

- Binding invariants: `INV-4` (code, not data), `INV-7` (soft deletes), `INV-8` (stable identity)
- Must not change: tables, vocabularies, migrations and `TARGET_MODEL_VERSION`; story 5.1 owns them.
- Must not change: `coa.sync`, the delete guard default and `coa_stub`, whose participations keep their funding keys (AD-50, AD-53).
- Must not change: the `ProjectMember` model in `coa.oscar`.
- Must not change: `PERSON_ROLES`; no Oscar label maps to `requester`.
- Must not change: project-level and work package participation keys, the work package role rule (E03 AD-31), and the merge of dates over activity links.
- Must not change: projects, fundings, organisations, organisation roles and file versions.
- Expected side effect: the first refresh on an existing database creates requester rows, updates work package rows and merged rows whose dates `projectmember` had widened, and soft-deletes rows only `projectmember` gave (E05 tech design, Component and state flows).

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E05-REQ-06, -07, AD-49 | Fixture activity with two principal investigators, links dated | Two requester participations with the AD-49 keys, the activity's funding and project keys, null dates and hours, label "Responsable scientifique" | Plugin test |
| AD-49 repeated links | One person with two live principal investigator links on one activity | One requester participation | Plugin test |
| AD-49 one per activity | One person principal investigator on two activities of one project | Two requester participations, one project-level `principal_investigator` participation | Plugin test |
| E05-REQ-08, -10 | Same fixtures | Each investigator has a project-level `principal_investigator` participation under its old key, `funding_key` null | Plugin test |
| E05-REQ-09 | A person with a mapped `projectmember` link only; a person whose `projectmember` dates are wider than their activity links | No participation for the first; the second's dates come from the activity links | Plugin test |
| E05-REQ-10 | Work package person with a mapped role on the activity | Participation with its old key and planned hours, `funding_key` null | Plugin test |
| AD-37 | Principal investigator link with `status` 0 or a null person | No requester participation | Plugin test |
| INV-7, INV-8 | Target database holding a live participation that only a `projectmember` link gave; `coa refresh` with `paris1` twice | First run soft-deletes that participation and keeps every other key; second run counts zero changes | End-to-end CLI test |
| AD-53 count | Local Paris 1 copy, before the re-run | Number of participations that come only from `projectmember`, noted in the plan, not in the repository | Manual, developer |
| AD-53 guard | First refresh on the local copy | Run `succeeded`, or a guard failure followed by the key check, one raised run and the restored setting | Manual, developer |
| SC-1 | Refreshed local copy; an activity with two principal investigators | Two requester participations with its funding key and no dates; two project-level `principal_investigator` participations | Manual, person |
| E05-REQ-11, INV-4 | Committed `docs/coa-target-model.md` | Title says 0.3.0; no real Paris 1 name, key, identifier, amount or text | Manual review, person |
| E05-REQ-12, AD-50, E05-REQ-01 | Same document | Diagram shows funding dates and the requester-only funding link; participation table lists four rows (two investigators, two requesters); no `*_institution` role | Review |
| INV-5 | Whole suite | Lint, `mypy --strict`, tests, stub and Paris 1 plugins green | CI |

Verify: after a `coa refresh` with `paris1` on a local copy of Paris 1's Oscar, an activity with two principal investigators shows two `requester` participations carrying its funding key, and no live participation comes from `projectmember` alone.

## References

- parent — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-acceptance-fixes/epic-acceptance-fixes.md, sections Requirements, Done when
- architecture — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-acceptance-fixes/arch-epic-acceptance-fixes/arch-epic-acceptance-fixes.md, sections Story seam contracts (Requester participation, Participation sources), Component and state flows, AD-49, AD-50, AD-53, Open questions
- architecture — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/arch-epic-paris1-plugin/arch-epic-paris1-plugin.md, sections Story seam contracts, AD-30, AD-31 as amended, AD-37
- companion — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/paris1-mapping.md, section Person roles
- acceptance — docs/initiative-1-acceptance.md, findings P1, P2

## Notes

- Decision (2026-12-19): Risk high. A wrong requester ties a person to a funding they did not request in the graph, and a wrong source soft-deletes real participations. Check beyond the criteria: on the local copy, compare the number of requester participations with a read-only count of distinct live (activity, principal investigator) links of in-scope activities, kept out of the repository.
- Decision (2026-12-19): The story starts from the uncommitted 0.2.0 draft `docs/coa-target-model.md`. Its Volumes table stays as is; the participation line gains the requester rows.
- Decision (2026-12-19): The developer's `projectmember` count settles the E05 tech design's open question; the count goes in the plan only.

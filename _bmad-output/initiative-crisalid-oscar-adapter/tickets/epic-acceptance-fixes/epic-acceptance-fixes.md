---
type: epic
title: "Initiative acceptance findings fixed"
parent: initiative-crisalid-oscar-adapter
covers: [E05]
okrs: [SC-1]
invariants: [INV-4, INV-5, INV-7, INV-8, INV-9]
sources:
  - docs/initiative-1-acceptance.md
  - _bmad-output/initiative-crisalid-oscar-adapter/initiative-crisalid-oscar-adapter.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/epic-paris1-plugin.md
companions:
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-acceptance-fixes/arch-epic-acceptance-fixes/arch-epic-acceptance-fixes.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/paris1-mapping.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/arch-epic-paris1-plugin/arch-epic-paris1-plugin.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md
after: [epic-paris1-plugin]
refined: true
risk: high
---

# Initiative acceptance findings fixed

## Description

The initiative acceptance test raised three findings ([acceptance note](../../../../docs/initiative-1-acceptance.md)). Organisation roles that point at laboratories or departments are renamed from `*_institution` to `*_structure` (P3). Principal investigators are linked to the fundings they requested, and people come from activities only (P2.1). The target-model document becomes a versioned, anonymised reference that shows funding dates and every participation (P1, P2.2). The published model moves to 0.3.0. A later finding widens the Paris 1 scope to internal calls for projects, which were left out without a log line.

## Outcome

CDB maintainers import organisation roles named for what they are, see which principal investigators requested each funding, and read a versioned target-model document that matches the data. Paris 1's internal calls for projects reach them too, and each refresh log counts what the type filter left out.

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Stories |
| --- | --- | --- | --- | --- | --- | --- | --- |
| SC-1 | First institution's in-scope projects visible in the graph | Acceptance test found three gaps | Paris 1 in-scope projects visible in the graph through CDB, with the three findings fixed | Not set (brief) | Not set (brief) | Acceptance re-run on the Paris 1 intermediate database | 5.2, 5.3 |

## Invariants

Bound by the initiative's INV-4, INV-5, INV-7, INV-8 and INV-9.

## Requirements

- **E05-REQ-01 — Structure role names:** The `coa` organisation role vocabulary shall hold `host_structure` and `managing_structure` in place of `host_institution` and `managing_institution` (P3).
- **E05-REQ-02 — Existing rows renamed:** The 0.3.0 migration shall rename existing `host_institution` and `managing_institution` organisation role rows, soft-deleted rows included, and move their `updated_at`.
- **E05-REQ-03 — Requester role:** The `coa` participation role vocabulary shall add `requester` (P2.1).
- **E05-REQ-04 — Model version:** The 0.3.0 migration shall set `coa_meta.model_version` to `0.3.0` (INV-9).
- **E05-REQ-05 — Paris 1 structure roles:** `coa_paris1` shall map "Composante responsable" to `host_structure`, and "Composante de gestion" and "Tutelle gestionnaire" to `managing_structure`.
- **E05-REQ-06 — Requester participations:** `coa_paris1` shall return one `requester` participation per principal investigator of each in-scope activity, with that activity's funding key and project key (P2.1).
- **E05-REQ-07 — Several requesters:** WHEN an in-scope activity has several principal investigators, `coa_paris1` shall return a `requester` participation for each of them (P2.2).
- **E05-REQ-08 — Project-level investigator kept:** `coa_paris1` shall keep each principal investigator's project-level `principal_investigator` participation beside their `requester` participations.
- **E05-REQ-09 — Activity people only:** `coa_paris1` shall build participations from activity person links only and leave out project-level person links (`projectmember`).
- **E05-REQ-10 — Funding key on requesters only:** `coa_paris1` shall leave the funding key empty on every participation except `requester` ones, work package participations included.
- **E05-REQ-11 — Versioned anonymised document:** The repository shall hold `docs/coa-target-model.md` for model 0.3.0, with an anonymised example project and no real Paris 1 data (INV-4).
- **E05-REQ-12 — Document completeness:** The document's diagram and tables shall show funding start and end dates and every participation of the example project, requesters included (P1, P2.2).
- **E05-REQ-13 — Several root types:** `coa_paris1` shall take only activities whose type is a configured root type or a descendant of one.
- **E05-REQ-14 — Imported once:** WHEN an activity's type sits under several configured root types, `coa_paris1` shall return that activity's records once.
- **E05-REQ-15 — Default root types:** `coa_paris1` shall use "Subventions" and "Appels à projets internes" as its default root types.
- **E05-REQ-16 — Root types setting:** `coa_paris1` shall read its root types from `COA_PARIS1_ROOT_ACTIVITY_TYPES`, a JSON list of exact `activitytype` labels.
- **E05-REQ-17 — Invalid root types:** IF `COA_PARIS1_ROOT_ACTIVITY_TYPES` is an empty list or holds a blank label, THEN `coa refresh` shall fail with a configuration error.
- **E05-REQ-18 — Replaced setting refused:** IF `COA_PARIS1_ROOT_ACTIVITY_TYPE` is set, THEN `coa refresh` shall fail with a configuration error that names `COA_PARIS1_ROOT_ACTIVITY_TYPES`.
- **E05-REQ-19 — One match per label:** IF a root label matches zero or several `activitytype` rows, THEN `coa refresh` shall fail and write nothing to the target tables.
- **E05-REQ-20 — Match error content:** The root label error shall name the label and its number of matches.
- **E05-REQ-21 — Type exclusions logged:** Each refresh shall log, per activity type, null included, the count of activities with a project and a mapped status left out by their type.
- **E05-REQ-22 — Labels and counts only:** The type exclusion log shall hold no activity or project data.

## Story Coverage Matrix

| Story | Chunky Vertical Slice | Requirements Covered | Binding Invariants | OKRs Moved |
| --- | --- | --- | --- | --- |
| **5.1** | The 0.3.0 migration renames the structure roles and adds `requester`; Paris 1 maps to the new names | E05-REQ-01, E05-REQ-02, E05-REQ-03, E05-REQ-04, E05-REQ-05 | INV-5, INV-7, INV-9 | — |
| **5.2** | Paris 1 principal investigators become requesters of their fundings, people come from activities only, and the target-model document is versioned and checked against Paris 1 data | E05-REQ-06, E05-REQ-07, E05-REQ-08, E05-REQ-09, E05-REQ-10, E05-REQ-11, E05-REQ-12 | INV-4, INV-7, INV-8 | SC-1 |
| **5.3** | Paris 1 internal calls for projects enter the scope through several root types, and each refresh logs what the type filter left out | E05-REQ-13, E05-REQ-14, E05-REQ-15, E05-REQ-16, E05-REQ-17, E05-REQ-18, E05-REQ-19, E05-REQ-20, E05-REQ-21, E05-REQ-22 | INV-4, INV-5, INV-8 | SC-1 |

## Done when

- After the migration and a `coa refresh` with `coa_paris1` on a local copy of Paris 1's Oscar, `coa_meta.model_version` reads `0.3.0` and no organisation role row holds `host_institution` or `managing_institution` (E05-REQ-01, E05-REQ-02, E05-REQ-04, INV-9).
- On the same copy, an activity with two principal investigators gives two `requester` participations carrying its funding key and no dates, and each investigator keeps a project-level `principal_investigator` participation (E05-REQ-06 to E05-REQ-08).
- On the same copy, only `requester` participations carry a funding key, and no live participation comes from a `projectmember` link; participations that came only from one are soft-deleted, with the one-run delete guard step if the guard stops the refresh (E05-REQ-09, E05-REQ-10, INV-7, AD-53).
- `docs/coa-target-model.md` is committed, holds no real Paris 1 data, and shows funding dates, requesters and the renamed roles (E05-REQ-11, E05-REQ-12, INV-4).
- On the same copy, a refresh with the default root types writes the activities under "Appels à projets internes" that have a project and a mapped status, with their projects, and logs the remaining type exclusions (E05-REQ-13, E05-REQ-15, E05-REQ-21).
- CI runs lint, `mypy --strict`, the tests and both plugins green (SC-3, INV-5).

## Boundaries

- Non-goal: changes to how project, funding or organisation records are mapped; funding dates are already exported (P1 is a document gap). Story 5.3 changes only which activities are in scope.
- Non-goal: other renames in the role vocabularies.
- Non-goal: production deployment on the Paris 1 Oscar VM.
- Touch point: CDB import DAG — reads the renamed roles and the `requester` participations; owner: CDB maintainers.

## References

- architecture — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-acceptance-fixes/arch-epic-acceptance-fixes/arch-epic-acceptance-fixes.md, sections Story seam contracts, Data schema and migrations, AD-49 to AD-53
- parent — _bmad-output/initiative-crisalid-oscar-adapter/initiative-crisalid-oscar-adapter.md, section Capabilities
- acceptance — docs/initiative-1-acceptance.md, findings P1, P2, P3
- architecture — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/arch-epic-paris1-plugin/arch-epic-paris1-plugin.md, sections Story seam contracts, AD-30, AD-31
- architecture — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/arch-epic-target-model/arch-epic-target-model.md, section Story seam contracts (vocabularies)
- companion — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/paris1-mapping.md, sections Person roles, Organisation roles

## Notes

- Decision (2026-12-18): P1 and P2.2 are document gaps, not data gaps. Funding dates are already exported, and both principal investigators of the example activity appear in Oscar and in the participation table; only the diagram left them out.
- Decision (2026-12-18): Participations are project-level and built only from activity person links; project-level person links (`projectmember`) are no longer read. This supersedes the E03 decision that kept and merged them (E03 AD-31).
- Decision (2026-12-18): Every principal investigator of an activity is also attached to that activity's funding as a `requester` participation. It is the only direct link from a person to a funding in the target model.
- Decision (2026-12-18): Work package participations no longer carry a funding key. This supersedes E03 AD-31 for work packages.
- Decision (2026-12-18): The renames and the `requester` role are one breaking change; the model moves to 0.3.0, the pre-1.0 minor bump.
- Decision (2026-12-18): A new epic holds the fixes; the done E01 and E03 epics stay closed.
- Decision (2026-12-18): `docs/coa-target-model.md` is anonymised and committed; the acceptance note was anonymised before commit.
- Decision (2026-12-18): Two stories in one lane; both touch `coa.target` vocabularies and `coa_paris1`. Story 1 carries the single 0.3.0 migration, so story 2 changes no schema.
- Decision (2026-12-18): A requester participation has no start date, end date or planned hours; its key is `oscar:participation:<project.id>:<person.id>:requester:<activity.id>` (E05 AD-49, INV-8).
- Decision (2026-12-19): The stories cite the E05 tech design, AD-49 to AD-53, which amends E01 AD-15 and E03 AD-30 and AD-31.
- Decision (2026-12-23): Paris 1 internal calls for projects are in scope. E05-REQ-13 to E05-REQ-20 supersede E03-REQ-02's single "subvention" root, the root type rules and setting name of E03 AD-29, and the single-label rule of E03 AD-35. The rest of AD-29 (project set, 14 mapped statuses) stands.
- Decision (2026-12-23): Story 5.3 follows 5.2 in the same lane; both change `coa_paris1`. It changes no schema, so the model stays at 0.3.0.

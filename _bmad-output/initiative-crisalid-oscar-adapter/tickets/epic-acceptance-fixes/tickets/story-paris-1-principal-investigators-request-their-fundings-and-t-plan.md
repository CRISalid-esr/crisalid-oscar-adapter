---
title: 'Paris 1 principal investigators request their fundings, and the target-model document matches the data'
type: feature
ticket: '2'
created: '2026-12-19'
status: built
baseline_revision: 'c50c8d08c06b70221c2d8c826bac3423ff9fd5d6'
route: full
route_source: auto
risk: high
review: quick
review_source: pinned
lenses_ran: [quick]
review_loop_iteration: 0
context:
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-acceptance-fixes/epic-acceptance-fixes.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-acceptance-fixes/arch-epic-acceptance-fixes/arch-epic-acceptance-fixes.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/arch-epic-paris1-plugin/arch-epic-paris1-plugin.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/paris1-mapping.md
  - institutions/paris1/src/coa_paris1/plugin.py
  - tests/institutions/paris1/test_mapping.py
  - tests/institutions/paris1/test_refresh.py
  - tests/institutions/paris1/paris1_rows.sql
  - docs/coa-target-model.md
  - docs/initiative-1-acceptance.md
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Traces:** E05-REQ-06, E05-REQ-07, E05-REQ-08, E05-REQ-09, E05-REQ-10, E05-REQ-11, E05-REQ-12, SC-1, INV-4, INV-7, INV-8

**Problem:** Acceptance found that the target model cannot say which principal investigators requested a funding, and that a second principal investigator is missing (P2). `coa_paris1` also merges project-level `projectmember` links that no activity confirms. The target-model document is an untracked 0.2.0 draft that omits funding dates (P1).

**Approach:** `coa_paris1` builds every participation from live, mapped `activityperson` links only. It adds one `requester` participation per in-scope activity and principal investigator, keyed per AD-49, and sets `funding_key` on requesters only. `docs/coa-target-model.md` moves to 0.3.0, anonymised, with funding dates, requester rows and the structure roles.

## Boundaries & Constraints

**Always:** INV-4 (synthetic test rows; no real Paris 1 name, key, identifier, amount or text in the doc), INV-7 (lost participations are soft-deleted by `coa refresh`, never removed), INV-8 (every existing key is unchanged; requester key `oscar:participation:<project.id>:<person.id>:requester:<activity.id>`). Requester: `project_key` and `funding_key` from the same activity; null `start_date`, `end_date`, `planned_hours`; `source_role_label` = the link's `user_role.role_id`. Project-level merge per (project, person, role) keeps its earliest-start / latest-end rule, with a null winning (AD-31). Work package role rule (`ROLE_PRIORITY`) unchanged. AD-37 live-link filter applies to requester links.

**Never:** change tables, vocabularies, migrations or `TARGET_MODEL_VERSION` (story 5.1); touch `coa.sync`, the delete guard default, `coa_stub`, the `ProjectMember` model in `coa.oscar`, or `PERSON_ROLES`; change projects, fundings, organisations, organisation roles or file versions; write to the Oscar database; commit the `projectmember` count or any real Paris 1 value.

## I/O & Edge-Case Matrix

| ID | Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----|----------|--------------|---------------------------|----------------|
| E05-REQ-06, -07, AD-49 | Two PIs on one activity | Activity with two persons each holding a live, dated `Responsable scientifique` link | Two `requester` participations with AD-49 keys, the activity's `funding_key` and `project_key`, null dates and hours, label "Responsable scientifique" | No error expected |
| AD-49 | Repeated links | One person, two live PI links on one activity | One requester participation | No error expected |
| AD-49 | One per activity | One person PI on two activities of one project | Two requester participations; one project-level `principal_investigator` participation | No error expected |
| E05-REQ-08, -10 | Investigator kept | Same fixtures | Project-level `oscar:participation:<p>:<person>:principal_investigator` present, `funding_key` null | No error expected |
| E05-REQ-09 | `projectmember` ignored | Person with a mapped `projectmember` link only; person whose `projectmember` dates are wider than their activity links | No participation for the first; the second's dates come from the activity links only | No error expected |
| E05-REQ-10 | Work package | Work package person with a mapped role on the activity | Old key, old role and planned hours; `funding_key` null | No error expected |
| AD-37 | Dirty PI link | PI link with `status` 0, or a null person | No requester participation | No error expected |
| INV-7, INV-8 | Lost participation, end to end | `coa refresh` with `paris1` after a run whose snapshot also held a project-level participation absent from activity links; then refresh again | First run soft-deletes that participation only and keeps every other key live; second run counts zero changes | No error expected |

</frozen-after-approval>

## Code Map

- `institutions/paris1/src/coa_paris1/plugin.py` -- `transform` (~:104) wires the participation builders. `_PersonLink` (~:280): `activity_id` becomes `int`, the docstring drops `projectmember`. `_Link` alias (~:301) and the `ProjectMember` import go. `_merged_participations` (~:405) loses `session`, `activities` and the `projectmember` read; grouping and date merge stay. `_work_package_participations` (~:460) drops `funding_key=`; the `assert link.activity_id is not None` goes. New `_requester_participations(activity_links)`. Reuse `_key`, `_sorted`.
- `institutions/paris1/src/coa_paris1/mapping.py` -- `PERSON_ROLES`, `ROLE_PRIORITY`: read, do not edit.
- `src/coa/target/vocab.py` -- `ParticipationRole.REQUESTER` exists (story 5.1).
- `tests/institutions/paris1/paris1_rows.sql` -- Ada (person 1) is PI on activities 1 and 2, so she already gives two requesters (one per activity). `projectmember` 1 widens Ada's PI dates to 2019-09-01..2026-06-30. Link 6 (status 0) and link 7 (null person) are dirty PI links. Leave rows as they are; add case-specific rows inside the tests, as the file already does.
- `tests/institutions/paris1/test_mapping.py` -- tests to update: `test_merged_participations` (~:330; key list now includes requesters, Ada's PI dates become 2020-01-01..2025-05-31), `test_merge_takes_earliest_start_and_latest_end` (~:348; uses `projectmember` 100), `test_work_package_participations` (~:367; `funding_key` → None), `test_dirty_project_and_work_package_person_links` (~:524; its `projectmember` rows now give nothing).
- `tests/institutions/paris1/test_refresh.py` -- `participation` count 4 → 6 in counts and `{"created": ...}` (:127, :158). `Env`, `_run`, `_counts_of` are reused for the INV-7 test.
- `tests/integration/test_cli_refresh.py:149` -- `_use_plugin` pattern (monkeypatch `cli.load_plugin`) for the INV-7 test's seeding run.
- `docs/coa-target-model.md` -- committed 0.2.0 draft (c50c8d0), the story's starting point.
- Local Paris 1 copy: Oscar `oscar_kusanagi_dev` on :5432 (read-only role), target `coa` on :5433, from `.env`.

## Tasks & Acceptance

**Execution:**
- [x] `institutions/paris1/src/coa_paris1/plugin.py` -- activity links only; requester builder; no funding key on work packages -- E05-REQ-06 to -10.
- [x] `tests/institutions/paris1/test_mapping.py` -- update the four tests above; add a test per matrix row (two PIs, repeated links, one per activity, `projectmember` ignored, dirty PI links) -- plugin proof.
- [x] `tests/institutions/paris1/test_refresh.py` -- counts to 6 participations; new INV-7/INV-8 test: run 1 via `_use_plugin`-style wrapper around `Paris1Plugin` adding a project-level participation (e.g. `oscar:participation:1:3:project_member`, person 3 plus its `PersonRecord`), run 2 real (that key soft-deleted, every other key live and unchanged), run 3 zero changes -- end to end.
- [x] `docs/coa-target-model.md` -- see Design Notes -- E05-REQ-11, -12, AD-50, E05-REQ-01.
- [x] Local copy, before the re-run: read-only count of live project-level participations in `coa.participation` that the new code would not produce (only from `projectmember`), recorded in Implementation Notes only. Bring the target to head (`0006`) if needed, run `coa refresh`; on a `participation` guard failure, check that the deleted keys are project-level ones of projects still in scope, run once with a raised `COA_MAX_DELETE_RATIO` set on the command line, and leave `.env` unchanged -- AD-53.
- [x] Local copy, after: number of requester rows = read-only count of distinct live (in-scope activity, PI) links; no live participation from `projectmember` alone; only requesters carry `funding_key`. Counts in Implementation Notes only -- risk check.

**Acceptance Criteria:**
- INV-5: WHEN CI runs, ruff check, ruff format check, `mypy --strict`, pytest and the Paris 1 plugin job shall pass.
- E05-REQ-09: WHEN `coa_paris1` is searched, it shall not reference `ProjectMember` or `projectmember` in code.
- E05-REQ-11: The committed document shall be titled for model version `0.3.0`, and none of its keys, names or identifiers shall match a row of the local Oscar copy.
- SC-1: WHEN the refresh on the local copy succeeds, a person shall find two requester participations for an activity with two principal investigators.

## Implementation Notes

- Local copy, before (read only): target at `0005`, model 0.2.0. 476 live participations; 3 live project-level participations the new code does not produce (projectmember only), 0 others. Participation delete ratio 0.006, under the 0.2 guard: AD-53 step not needed. `.env` unchanged.
- Target brought to `0006` with `alembic upgrade head`; `coa refresh` succeeded: participation created 480, updated 6, deleted 3; person deleted 1; organisation_role updated 609 (stale fingerprints, AD-51). Second refresh: zero changes.
- Local copy, after (read only): model 0.3.0, no `*_institution` role row. Live requesters 480 = distinct live (in-scope activity, PI) links in Oscar 480. 0 live non-requester rows with `funding_key`; 0 requesters with dates or hours. 467 live project-level participations, 0 without an activity link. 6 activities with two or more PIs, 6 fundings with two or more live requesters; sample: two requesters, no dates, each keeps the project-level PI (SC-1).
- Document: every example key, name and identifier checked read-only against the local Oscar copy. Replaced matches: person ids 3311/3412, organisation ids 410/412/415, contractdocument ids 731/736, typedocument ids 25/38, family names Morvan/Benedetti, lab name LAMA, uai U099. Final check: 0 matches.
- Target DB container `coa-dev-target-db-1` was started for the re-run and stopped afterwards.

## Plan Change Log

- INV-7 test: the injected lost participation is `oscar:participation:1:2:project_manager` (Blaise, already a person in the snapshot) instead of person 3, so the second run soft-deletes that key only and every other key, persons included, stays live. With person 3 the person row would also be soft-deleted (and the person delete guard, 1 of 3, would trip).
- `test_work_package_participations`: its `projectmember` insert is dropped; `test_project_member_links_are_ignored` covers E05-REQ-09.

## Review Triage Log

Pass 1 (quick): 3 findings (high 0, medium 0, low 1, false 2, maybe-false 0).

| Finding | Verdict | Route | Evidence |
|---|---|---|---|
| Implementation Notes hold local Paris 1 counts that would enter git if this plan is committed | false (rejected) | — | Names no defect in the code; the plan file stays uncommitted and the maintainer decides how to commit it. |
| `test_project_member_links_are_ignored`: Blaise's `(None, None)` assertion passes with or without `projectmember` | low | patch | Activityperson 4 has null dates, so a null wins either way. Fixed: the test dates link 4 at 2022-03-01..2024-03-31 and asserts those dates; 504 passed. |
| Doc keeps unchecked keys and identifiers (`oscar:project:1042`, `oscar:activity:2087`, activityorganization 5521-5523, `2025DRI01234`, nns, siret, uai) | false | — | Read-only queries on the local Oscar copy: 0 matches for each, and for TIDES, the new ids, names and lab. |

## Design Notes

Builder shape: `_person_links` stays the only Oscar read for people. Three pure functions take its output: merged (project-level), requesters (filter `role == PRINCIPAL_INVESTIGATOR`, dedupe on `(activity_id, person_id)`), and work packages. Requester label: the first link's `role_label`; all are "Responsable scientifique".

```python
ParticipationRecord(
    source_key=f"oscar:participation:{link.project_id}:{link.person_id}:requester:{link.activity_id}",
    project_key=_key("project", link.project_id),
    person_key=_key("person", link.person_id),
    role=ParticipationRole.REQUESTER,
    funding_key=_key("activity", link.activity_id),
    source_role_label=link.role_label,
)
```

Document edits: title 0.3.0. Diagram: `funding` gains `start_date` / `end_date`. The `funding ||--o{ participation` label becomes "funding_key (requester only)". The `participation` entity shows `funding_key` "oscar:activity:2087 (requester only)". Organisation role becomes `host_structure`. Participation table: four rows, two PIs (null funding key) and two requesters (`oscar:participation:1042:<person>:requester:2087`, funding `oscar:activity:2087`, null dates). Role vocabulary adds `requester`. Organisation role vocabulary uses `host_structure` and `managing_structure`. Volumes keep their numbers; the participation line adds requester rows. The graph-conversion bullet says only `requester` participations carry a funding. Check every example key, name and identifier against the local Oscar copy with read-only queries; replace any match with a value absent from it.

## Verification

**Commands:**
- `uv run pytest tests/institutions/paris1` -- expected: all pass.
- `uv run ruff check . && uv run ruff format --check . && uv run mypy` -- expected: clean.
- `uv run pytest` -- expected: all pass.
- `grep -rni "projectmember" institutions/paris1/src` -- expected: no match.

**Manual checks:**
- Local copy: requester count equals the distinct live (activity, PI) count; the SC-1 activity shows two requesters with its funding key and no dates (person).
- `docs/coa-target-model.md`: title 0.3.0, four participation rows, no `*_institution` role, no real Paris 1 value (person review).

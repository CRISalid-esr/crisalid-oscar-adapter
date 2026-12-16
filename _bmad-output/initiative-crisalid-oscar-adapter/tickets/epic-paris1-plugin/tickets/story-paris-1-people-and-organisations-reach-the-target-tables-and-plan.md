---
title: 'Paris 1 people and organisations reach the target tables, and Paris 1 runs for real'
type: feature
ticket: '2'
created: '2026-12-15'
status: built
baseline_revision: '908993f18892ae180ce19379f16188c66b5b05cd'
route: full
route_source: auto
risk: high
review: quick
review_source: pinned
lenses_ran: [quick]
review_loop_iteration: 0
context:
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/arch-epic-paris1-plugin/arch-epic-paris1-plugin.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/paris1-mapping.md
  - _bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Traces:** E03-REQ-12, E03-REQ-13, E03-REQ-14, E03-REQ-15, E03-REQ-16, E03-REQ-17, E03-REQ-18, E03-REQ-19, E03-REQ-23; SC-1, SC-2; INV-1, INV-4, INV-5, INV-8; AD-21, AD-30, AD-31, AD-32, AD-37

**Problem:** `coa_paris1` returns only projects, fundings and file versions, so Paris 1's work packages, participations, organisation roles, persons and organisations never reach the target tables, and no real Paris 1 refresh has been run or timed.

**Approach:** Extend `Paris1Plugin.transform` with work packages, merged and work package participations, organisation roles, then persons and organisations as the closure of those references (parent chain, cycle broken); add the three `organization` identifier columns to the read model and fixture schema; test on synthetic rows; then the maintainer runs the real-data checks and the spine records the refresh interval.

## Boundaries & Constraints

**Always:** INV-1 (read only through the given session), INV-4 (synthetic fixtures only; nothing from the real Oscar copy enters the repo but the refresh interval in the spine), INV-5 (no Paris 1 value in `src/coa/`), INV-8 (keys of the companion and AD-30). Person role, organisation role and identifier tables are constants in `coa_paris1.mapping` (AD-35). Each record kind sorted by `source_key`. Every `*_key` and `parent_key` names a snapshot record (AD-21). Link, work package and work package person rows with `status` 0 or a null person, organisation, activity, project, work package or role leave scope silently; a null `status` stays (AD-37). Activities, persons and organisations get no `status` filter. Identifiers trimmed; empty dropped.

**Decision (2026-12-15, user):** A work package participation has no start or end date; both stay null.

**Never:** change story 3.1's project, funding and file version records or the stub's; change the target schema or `TARGET_MODEL_VERSION`; read `projectpartner`; write to Oscar (the maintainer makes the SC-2 changes in Oscar); run tests or CI against the real Oscar copy; deploy or schedule on the Paris 1 Oscar VM; the CDB import.

## I/O & Edge-Case Matrix

| ID | Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----|----------|--------------|---------------------------|----------------|
| E03-REQ-23 | Read model | Fixture schema and `coa.oscar` with `tvaintra`, `duns`, `ldapsupanncodeentite` | Columns read back; schema drift test passes | — |
| E03-REQ-12 | Work packages | In-scope activity with two work packages, one `status` 0 | One `work_package` record `oscar:workpackage:<id>`, `parent_key` the activity's project | — |
| E03-REQ-13, -14, AD-30, AD-31 | Merge | Same person, same mapped role on two activities and on the project, different dates; an unmapped role | One participation `oscar:participation:<project>:<person>:<role>`, `funding_key` null, earliest start, latest end (calendar days in `COA_OSCAR_TIMEZONE`); nothing for the unmapped role | — |
| E03-REQ-14 | Open end | One merged link with a null end | Participation end null | — |
| E03-REQ-15, AD-31 | WP persons | One with two mapped roles on the activity, one with none | One participation `oscar:workpackageperson:<id>`, role `principal_investigator`, `funding_key` the activity, `planned_hours` = duration; none for the second | — |
| E03-REQ-16 | Persons | With and without `ladaplogin`; one in no returned participation | Two person records, one `local` identifier; third absent | — |
| E03-REQ-17, -18 | Org roles | "Financeur" and "Composante de gestion" links; an unmapped role; a `projectpartner` link | `funder` and `managing_institution`, project and funding keys, link dates as days; nothing else | — |
| E03-REQ-19, AD-32 | Organisations | Organisation with a grandparent; two organisations parenting each other; all identifier columns | Grandparent returned; lower id of the cycle has `parent_key` null; identifiers per the companion | One log line naming the changed key |
| AD-37 | Dirty rows | Link rows with a null person or `status` 0 | Rows left out | refresh succeeds |
| AD-21, INV-8 | End to end | `coa refresh` with `paris1`, twice | First `succeeded` with every table filled; second counts zero changes | — |

</frozen-after-approval>

## Code Map

- `institutions/paris1/src/coa_paris1/plugin.py` -- `Paris1Plugin.transform`, `_in_scope` (returns `Activity` list), `_key`, `_sorted` (widen its type bound). Do not change project, funding or file version logic.
- `institutions/paris1/src/coa_paris1/mapping.py` -- add `PERSON_ROLES` (`user_role.role_id` → `ParticipationRole`), `ROLE_PRIORITY`, `ORGANISATION_ROLES` (`organizationrole.label` → `OrganisationRoleType`), `ORGANISATION_IDENTIFIERS` (column → `OrganisationIdentifierType`); extend `__all__`.
- `src/coa/oscar/model.py` -- `Organization`: add `tvaintra`, `duns`, `ldapsupanncodeentite` (`String(255)`, nullable). Links: `ActivityPerson`, `ProjectMember`, `ActivityOrganization` (`roleobj`, `datestart`/`dateend` as aware `OscarTimestamp`), `WorkPackage`, `WorkPackagePerson` (`duration: int`), `Person`, `Organization.parent_id`, `typeobj`.
- `tests/fixtures/oscar_schema.sql` -- `CREATE TABLE organization`: the three columns as `varchar(255)`.
- `tests/integration/test_oscar_read_model.py:23` -- drift test (fixture vs mapped classes); covers E03-REQ-23 unchanged.
- `src/coa/target/records.py` -- `ParticipationRecord`, `OrganisationRoleRecord`, `PersonRecord`, `OrganisationRecord`; `vocab.py` enums.
- `src/coa/sync/refresh.py:80-92, 216` -- reference checks and cross-tree check: a participation's `funding_key` must share the project tree of its `project_key`.
- `tests/institutions/paris1/paris1_rows.sql` -- extend with synthetic persons, organisations, roles, links, work packages (header comment lists them).
- `tests/institutions/paris1/test_mapping.py` -- `_transform`, `_by_key`, `_events`; `test_scope_...` asserts empty persons/orgs/participations/roles and the project key list: update.
- `tests/institutions/paris1/test_refresh.py:118` -- end-to-end counts: update.
- `tests/institutions/paris1/test_no_institution_in_coa.py` -- forbidden labels from `STATUSES`, `CURRENCIES`: add the role labels.
- `_bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md:253, 316` -- refresh interval line; open question to delete once measured.

## Tasks & Acceptance

**Execution:**
- [x] `src/coa/oscar/model.py`, `tests/fixtures/oscar_schema.sql` -- add the three `organization` columns -- E03-REQ-23.
- [x] `institutions/paris1/src/coa_paris1/mapping.py` -- role, priority and identifier tables -- AD-35.
- [x] `institutions/paris1/src/coa_paris1/plugin.py` -- `_work_packages`, `_participations` (merged + work package), `_organisation_roles`, `_persons`, `_organisations` (closure, parent chain, cycle break + log); `transform` fills every snapshot field -- E03-REQ-12..19, AD-30..32, AD-37.
- [x] `tests/institutions/paris1/paris1_rows.sql` -- synthetic rows for every matrix row.
- [x] `tests/institutions/paris1/test_mapping.py` -- one test per matrix row; update the scope test.
- [x] `tests/institutions/paris1/test_refresh.py` -- end-to-end counts for all seven tables; second run zero changes.
- [x] `tests/institutions/paris1/test_no_institution_in_coa.py` -- add person and organisation role labels to the forbidden list.
- [x] HITL: maintainer runs SC-1 and SC-2 against the local Paris 1 Oscar copy and the ticket's risk check (person and organisation counts vs a read-only count of referenced rows), results kept out of the repo, and reports the first full run's duration.
- [x] `_bmad-output/arch-spine-crisalid-oscar-adapter/arch-spine-crisalid-oscar-adapter.md` -- Operational envelope gives twice that duration; delete the refresh-duration open question.

**Acceptance Criteria:**
- SC-1: WHEN the maintainer runs `coa refresh` with `paris1` against the local Paris 1 Oscar copy, the run shall end `succeeded` with counts for every target table.
- SC-2: WHEN the maintainer creates, updates and deletes an in-scope record in that copy, the next run's per-table `counts` shall show at least one created, one updated and one deleted record.
- The spine's Operational envelope shall state twice the measured duration of the first full Paris 1 refresh.

## Implementation Notes

- Link loads go through `_live` (`status IS NULL OR status <> 0` plus non-null foreign keys) and `_where_in`, which splits `IN` lists into batches of 5000 ids. Roles are `selectinload`ed.
- Link dates are aware `OscarTimestamp`s already in `COA_OSCAR_TIMEZONE`, so `.date()` gives the calendar day; a fixture link at 00:30 checks the day is not shifted to UTC.
- The cycle log line carries `source_key` only; the "logs carry no activity content" test allows that field.
- Real data (2026-12-15, maintainer, local Paris 1 Oscar copy through a `SELECT`-only role; counts kept out of the repository):
  - SC-1: first full refresh `succeeded`, created rows in all seven tables, run row duration 14.4 s. Spine: shortest interval 30 s; open question deleted.
  - INV-8: an unchanged rerun counted zero changes in every table.
  - SC-2: an activity update was counted (one funding updated). The create and delete, and the risk check, were waived by the maintainer (2026-12-16).
- Review fix: `test_dirty_project_and_work_package_person_links` covers `projectmember` rows with a null person, role or project, a `workpackageperson` row with a null work package, and null-status rows of both, which stay.
- `tests/unit/test_open_document.py::test_unset_root_raises` sets `oscar_document_root=None` explicitly, so a local `.env` or environment value no longer breaks it.

## Plan Change Log

## Review Triage Log

**Pass 1 (quick lens):** high 0, medium 0, low 1, false 2, maybe-false 0.

| # | Finding | Verdict | Route | Evidence |
|---|---------|---------|-------|----------|
| 1 | SC-1, SC-2 and the risk check not shown in the diff | false | reject | Manual HITL checks, not a code defect; SC-1 since run by the maintainer, SC-2 and risk check in progress. |
| 2 | Spine gives no refresh interval figure | false | reject | HITL-dependent; filled after the first real run (30 s) and the open question deleted. |
| 3 | AD-37 fixtures lack `projectmember` null person/role, `workpackageperson` null work package, null-status rows on both | low | patch | Code filtered them (`_live`), no test proved it; added `test_dirty_project_and_work_package_person_links`. |

## Design Notes

- Load links with explicit `select`s filtered on in-scope activity ids / returned project ids, `status IS NULL OR status <> 0`, non-null foreign keys; `selectinload` roles. Avoid N+1 on the real copy.
- Merged participation: group mapped links by `(project_id, person_id, role)`; start = `None` if any link start is null else `min(d.date())`; same for end with `max`. `source_role_label` = `role_id`.
- Work package participation: role = first of `ROLE_PRIORITY` among the person's mapped `activityperson` roles on the work package's activity (project-level roles don't count); `project_key` = the work package key; `planned_hours` = `Decimal(duration).quantize(Decimal("0.01"))` to match `numeric(10,2)` and keep reruns change-free.
- Work package with a null `activity_id` never matches an in-scope activity, so it leaves scope.
- Organisation closure: walk `parent_id` from each referenced org, loading missing ancestors by id in batches until none are new. Cycle: for each strongly connected chain found during the walk, null the `parent_key` of its lowest id; `log.warning("organisation parent cycle broken", source_key=...)`.
- Organisation: `name` = `fullname` else `shortname`; `type_label` = `typeobj.label`; `country_code` = `codepays.upper()`.

## Verification

**Commands:**
- `uv run ruff check . && uv run ruff format --check .` -- clean.
- `uv run mypy` -- no errors.
- `uv run pytest tests/institutions/paris1 tests/integration/test_oscar_read_model.py` -- pass.
- `uv run pytest` -- full suite passes (stub unchanged).

**Manual checks (if no CLI):**
- SC-1, SC-2 and the risk check, by the maintainer against the local Paris 1 Oscar copy; nothing from it enters the repo.


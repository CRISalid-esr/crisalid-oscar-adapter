---
title: 'Paris 1 internal calls for projects are in the COA scope'
type: feature
ticket: '3'
created: '2026-12-23'
status: built
baseline_revision: 'd1daa43b85e4a4ae7f50b3af04afedb857363f7a'
route: full
route_source: auto
risk: medium
review: quick
review_source: pinned
lenses_ran: [quick]
review_loop_iteration: 0
context:
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-acceptance-fixes/epic-acceptance-fixes.md
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/arch-epic-paris1-plugin/arch-epic-paris1-plugin.md
  - institutions/paris1/src/coa_paris1/__init__.py
  - institutions/paris1/src/coa_paris1/settings.py
  - institutions/paris1/src/coa_paris1/mapping.py
  - institutions/paris1/src/coa_paris1/plugin.py
  - src/coa/cli.py
  - tests/institutions/paris1/test_mapping.py
  - tests/institutions/paris1/test_refresh.py
  - tests/institutions/paris1/test_no_institution_in_coa.py
  - tests/institutions/paris1/paris1_rows.sql
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Traces:** E05-REQ-13, E05-REQ-14, E05-REQ-15, E05-REQ-16, E05-REQ-17, E05-REQ-18, E05-REQ-19, E05-REQ-20, E05-REQ-21, E05-REQ-22, SC-1, INV-4, INV-5, INV-8

**Problem:** `coa_paris1` takes activities under one root type, "Subventions". Activities under "Appels à projets internes", and projects that have no other activity, are left out without a log line.

**Approach:** The scope accepts several root types, from a new JSON list setting that defaults to both labels; the old setting is refused. Each refresh logs, per type label, how many activities the type filter alone left out.

## Boundaries & Constraints

**Always:** INV-4 (synthetic test rows; the reported activity's and project's keys never enter the repository), INV-5 (generic common code), INV-8 (stable identity). Root labels are compared exactly, untrimmed. A settings error exits 1 with a `failed` run row, not 2. The project rule, the 14 mapped statuses and the unmapped-status log apply to every root.

**Never:** change `src/coa/`, tables, vocabularies, migrations, `TARGET_MODEL_VERSION`, source keys or any record mapping; write to the Oscar database; log a key, id, name or label of an activity or project; edit ticket files.

## I/O & Edge-Case Matrix

| ID | Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----|----------|--------------|---------------------------|----------------|
| E05-REQ-13, -15 | Default roots | Setting unset; activities typed as each root and as a descendant of each; one project with internal-call activities only | A funding for each, and that project's record | No error expected |
| E05-REQ-13 | Other rules kept | Internal-call activities without a project, or with an unmapped status | No record; the unmapped status counted in the status log | No error expected |
| E05-REQ-14 | Nested roots | "Subventions" and its child "ANR" | Same snapshot and same logs as "Subventions" alone | No error expected |
| E05-REQ-16 | Setting replaces defaults | `["ANR"]` | Only activities under "ANR" | No error expected |
| E05-REQ-16, -17 | Invalid value | `[]`; `["Subventions", "  "]`; `Subventions`; `"Subventions"` | Target tables empty | Exit 1; `failed` run row naming `COA_PARIS1_ROOT_ACTIVITY_TYPES` |
| E05-REQ-18 | Old setting | In the environment; in `.env`; empty; beside a valid new setting | Target tables empty | Exit 1; `failed` run row naming `COA_PARIS1_ROOT_ACTIVITY_TYPES` |
| E05-REQ-19, -20 | Root label match | Second label on 0 rows, on 2 rows, or with a trailing space, after a successful refresh | Target tables unchanged | Exit 1; `failed` run row with the label and 0, 2 or 0 matches |
| E05-REQ-21, -22 | Type exclusions | With a project and a mapped status: two of an out-of-root type, one without type; others without a project or with an unmapped status | One line per label, counts 2 and 1; the others not counted; label and count only | No error expected |
| INV-8 | Widened scope | Refresh with `["Subventions"]`, then with the defaults | First run's records keep their keys; none soft-deleted | No error expected |

</frozen-after-approval>

## Code Map

- `institutions/paris1/src/coa_paris1/settings.py` -- `Paris1Settings.root_activity_type` and `_not_blank`: replaced.
- `institutions/paris1/src/coa_paris1/mapping.py:35` -- `DEFAULT_ROOT_ACTIVITY_TYPE` and its `__all__` entry become `DEFAULT_ROOT_ACTIVITY_TYPES`, a tuple.
- `institutions/paris1/src/coa_paris1/plugin.py` -- `RootActivityTypeError` (:81, keep: already names label and matches), `Paris1Plugin.__init__` (:99), `_subtree` (:124), `_in_scope` (:142; its status log stays as is). Module docstring says "the root type".
- `institutions/paris1/src/coa_paris1/__init__.py` -- docstring and `create_plugin()`.
- `src/coa/cli.py` `_refresh_locked` -- read only: `factory()` runs inside the run, so a settings error already gives exit 1 and `ValidationError: <message>` in `run.error`.
- `tests/institutions/paris1/paris1_rows.sql` -- types 1 Subventions (1-4) > 2 ANR (2-3), 3 Prestations (5-6). Activities 11 (type 3) and 14 (no type) already count as exclusions, 1 each. Default runs now need the second root.
- `tests/institutions/paris1/test_mapping.py` -- `_transform(oscar, root=ROOT)` (:59), `test_root_type_must_be_unique` (:115, inserts type id 4 at 7-8), `test_a_child_type_as_root_narrows_the_scope` (:130), `test_settings` (end of file).
- `tests/institutions/paris1/test_refresh.py` -- `env` fixture deletes the old setting (:79), `test_paris1_loads_by_name` (:111), `DUPLICATE_ROOT` (id 4 at 7-8), `test_root_type_problems_fail_the_run`.
- `tests/institutions/paris1/test_no_institution_in_coa.py` -- `WORDS` uses the old constant.
- Local Paris 1 copy (read-only check, 2026-12-23): each default label matches exactly one type, no type has a null label.

## Tasks & Acceptance

**Execution:**
- [x] `institutions/paris1/src/coa_paris1/mapping.py`, `settings.py`, `__init__.py` -- default tuple, new setting, refusal of the old one -- E05-REQ-15 to -18.
- [x] `institutions/paris1/src/coa_paris1/plugin.py` -- `root_activity_types: Sequence[str]`; subtree as the union of the roots' intervals, one match check per label; type exclusion log -- E05-REQ-13, -14, -19 to -22.
- [x] `tests/institutions/paris1/paris1_rows.sql` -- add types "Appels à projets internes" (7-10) and a synthetic child (8-9), no activities; update the header comment; move the tests' duplicate roots to free ids and intervals -- existing counts stay valid.
- [x] `tests/institutions/paris1/test_mapping.py`, `test_refresh.py`, `test_no_institution_in_coa.py` -- update for the new names; one test per matrix row, plugin level for the first four rows and end to end for the rest; case rows inserted inside the tests.
- [x] `.env.example` -- commented `COA_PARIS1_ROOT_ACTIVITY_TYPES` with its default and format -- operators find the setting.
- [x] `arch-epic-paris1-plugin.md` -- settings table row, and an "Amended by" line (E05-REQ-13 to -22) under AD-29 and AD-35 -- the design matches the code.
- [x] Local copy -- `coa refresh` with the default setting; put aggregate counts only in Implementation Notes -- prepares the SC-1 check.

**Acceptance Criteria:**
- INV-5: WHEN CI runs, ruff check, ruff format check, `mypy --strict`, pytest and the Paris 1 plugin job shall pass.
- SC-1: WHEN the local copy refresh succeeds, a person shall find the reported internal-call activity and its project live in the target tables.

## Implementation Notes

Local copy refresh with the default setting (2026-12-23), exit 0, about 2 seconds:

- Created: 40 projects, 40 fundings, 16 persons, 80 participations, 119 organisation roles, 54 file versions. Nothing updated, deleted or restored.
- All 40 internal-call activities with a project and a mapped status are live, with their 40 projects; none of those projects has a "Subventions" activity in scope.
- Type exclusions: 2 type labels, 4 activities in total.
- Left for the maintainer: find the reported activity and its project among the live rows (SC-1).

## Plan Change Log

## Review Triage Log

Pass 1 (quick): 4 findings (high 0, medium 0, low 2, false 2, maybe-false 0).

| Finding | Verdict | Route | Evidence |
|---|---|---|---|
| E03 epic file gains `status: done`, against "Never: edit ticket files" | false | — | The maintainer approved that edit on this branch before planning; it unblocks story 5.3. The implementer did not touch the file. |
| E03 tech design still states one root type (scope list, failure paths) | low | patch | Lines 105 and 185, and the flowchart node at line 166, contradicted the settings table. Reworded for several root types. |
| SC-1 check not recorded | false | — | No code defect: SC-1 is a check by a person, handed to the maintainer. |
| `Paris1Plugin(())` would take every activity type | low | rejected | Real if built directly (`or_()` adds no criterion), but the only production call goes through `Paris1Settings`, which refuses an empty list; the fix adds a guard. |

## Design Notes

By default pydantic errors show the field name, and a bad JSON list raises an error without the variable name. `validation_alias` puts the variable name in the message, and `Json` reports bad JSON as a normal validation error. `BaseSettings` validates defaults, so both fields turn that off. This was tried against the installed version for every invalid value in the matrix.

```python
root_activity_types: Json[...list of strings, min 1, each with a non-space character...] = Field(
    default=DEFAULT_ROOT_ACTIVITY_TYPES,
    validation_alias="COA_PARIS1_ROOT_ACTIVITY_TYPES", validate_default=False)
root_activity_type: str | None = Field(  # refused: its validator always raises, naming the new one
    default=None, validation_alias="COA_PARIS1_ROOT_ACTIVITY_TYPE", validate_default=False)
```

Type exclusion log: event `"activities out of root types"`, fields `activity_type` and `count`, level info, sorted by label. It is a new event, so the existing `"activities out of scope"` status lines do not change. Count in SQL, grouped by label, with an outer join to `activitytype`; `NOT IN` alone drops null types, so test for null explicitly. No type is logged as `"null"`, like a null status; a type with a null label joins that line (none exists in the local copy).

## Verification

**Commands:**
- `uv run pytest tests/institutions/paris1` -- expected: all pass.
- `uv run ruff check . && uv run ruff format --check . && uv run mypy` -- expected: clean.
- `uv run pytest` -- expected: all pass.
- `git diff --stat dev-main -- src/coa` -- expected: empty.

**Manual checks:**
- Local copy: the maintainer finds the reported activity and project live in the target tables; the type exclusion lines list the types still left out.

---
id: 3
type: story
title: "Paris 1 internal calls for projects are in the COA scope"
parent: epic-acceptance-fixes
covers: [E05-REQ-13, E05-REQ-14, E05-REQ-15, E05-REQ-16, E05-REQ-17, E05-REQ-18, E05-REQ-19, E05-REQ-20, E05-REQ-21, E05-REQ-22]
okrs: [SC-1]
invariants: [INV-4, INV-5, INV-8]
context: [_bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-acceptance-fixes/epic-acceptance-fixes.md, _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/arch-epic-paris1-plugin/arch-epic-paris1-plugin.md, institutions/paris1/src/coa_paris1/__init__.py, institutions/paris1/src/coa_paris1/settings.py, institutions/paris1/src/coa_paris1/mapping.py, institutions/paris1/src/coa_paris1/plugin.py, src/coa/cli.py, tests/institutions/paris1/test_mapping.py, tests/institutions/paris1/test_refresh.py, tests/institutions/paris1/test_no_institution_in_coa.py, tests/institutions/paris1/paris1_rows.sql]
after: [2]
refined: true
hitl: true
risk: medium
---

# Paris 1 internal calls for projects are in the COA scope

## Description

Paris 1 activities under "Appels à projets internes" (for example the Sorb’Rising types), and the projects that have no other in-scope activity, reach the target tables. The Paris 1 scope accepts several root activity types, and each refresh logs how many activities the type filter alone left out. A person checks the reported missing activity and project on a local copy of Paris 1's Oscar.

## Requirements

- **E05-REQ-13 — Type filter:** `coa_paris1` shall accept an activity's type only when its `lft`/`rgt` interval equals or lies inside a root type's interval.
- **E05-REQ-13 — Other scope rules kept:** `coa_paris1` shall apply the project and mapped-status rules to activities under every root type.
- **E05-REQ-14 — Imported once:** WHEN an activity's type sits under several root types, `coa_paris1` shall return one funding record for that activity.
- **E05-REQ-15 — Defaults:** WHILE `COA_PARIS1_ROOT_ACTIVITY_TYPES` is unset, `coa_paris1` shall use the roots "Subventions" and "Appels à projets internes".
- **E05-REQ-16 — Setting replaces defaults:** WHEN `COA_PARIS1_ROOT_ACTIVITY_TYPES` holds a valid JSON list of labels, `coa_paris1` shall use exactly those labels as roots.
- **E05-REQ-16 — Exact labels:** `coa_paris1` shall compare each root label with `activitytype.label` exactly, without trimming.
- **E05-REQ-17 — Empty list:** IF the list is empty, THEN `coa refresh` shall fail with a configuration error that names `COA_PARIS1_ROOT_ACTIVITY_TYPES`.
- **E05-REQ-17 — Blank label:** IF the list holds an empty or whitespace-only label, THEN `coa refresh` shall fail with a configuration error that names `COA_PARIS1_ROOT_ACTIVITY_TYPES`.
- **E05-REQ-16 — Not a list:** IF the value is not a JSON list of strings, THEN `coa refresh` shall fail with a configuration error that names `COA_PARIS1_ROOT_ACTIVITY_TYPES`.
- **E05-REQ-18 — Old setting refused:** IF `COA_PARIS1_ROOT_ACTIVITY_TYPE` is set, THEN `coa refresh` shall fail with a configuration error that names `COA_PARIS1_ROOT_ACTIVITY_TYPES`.
- **E05-REQ-18 — Empty old setting:** `coa_paris1` shall treat an old setting with an empty value as set.
- **E05-REQ-18 — Old setting in `.env`:** `coa_paris1` shall refuse the old setting in the environment or the `.env` file, even when the new setting is also set.
- **E05-REQ-19 — One match per label:** IF a root label matches zero or several `activitytype` rows, THEN `coa refresh` shall fail without writing to the target tables.
- **E05-REQ-20 — Match error:** The error for a root label shall name that label and its number of matches.
- **E05-REQ-21 — Type exclusions:** Each refresh shall log, per activity type label, the count of activities outside every root with a project and a mapped status.
- **E05-REQ-21 — Null type:** WHEN activities with a project and a mapped status have no type, the refresh shall log their count as a null type.
- **E05-REQ-22 — Log content:** Each type exclusion line shall carry the type label and the count, and no activity or project data.
- **(SC-1) — Local check:** WHEN the local copy refresh succeeds, a person shall find the reported internal-call activity and its project in the target tables.

## Invariants & Boundaries

- Binding invariants: `INV-4` (code, not data), `INV-5` (generic common code), `INV-8` (stable identity)
- Must not change: the 14 mapped statuses, the rule that an activity needs a project, and the log of unmapped statuses, which now covers every root (E03 AD-29).
- Must not change: `src/coa/`, tables, vocabularies, migrations and `TARGET_MODEL_VERSION`.
- Must not change: source keys, and the mapping of every record kind.
- Must not change: the exit code of a `coa_paris1` configuration error, 1 with a `failed` run row (E03 tech design, Failure paths).
- Expected side effect: a project already in scope through a subvention can change status, dates, subjects and participations when it also has an internal-call activity.

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E05-REQ-13, -15 | Setting unset; activities typed as each default root and as a descendant of each; one project with internal-call activities only | A funding for each activity, and that project's record | Plugin test |
| E05-REQ-13 other rules | Internal-call activities without a project, or with an unmapped status | No record; the unmapped status counted in the existing status log | Plugin test |
| E05-REQ-14 | Roots "Subventions" and its child "ANR" | Same snapshot, unmapped-status log and type exclusion log as with "Subventions" alone | Plugin test |
| E05-REQ-16 | Setting `["ANR"]` | Only activities under "ANR" | Plugin test |
| E05-REQ-16, -17 | Setting `[]`; `["Subventions", "  "]`; `Subventions` (not JSON); `"Subventions"` (a string) | Exit 1, `failed` run row naming `COA_PARIS1_ROOT_ACTIVITY_TYPES`, target tables empty | End-to-end CLI test |
| E05-REQ-18 | Old setting in the environment; old setting in `.env`; old setting with an empty value; both settings set | Exit 1, `failed` run row naming `COA_PARIS1_ROOT_ACTIVITY_TYPES`, target tables empty | End-to-end CLI test |
| E05-REQ-19, -20 | Second root label absent; second root label on two rows; label with a trailing space | Exit 1, `failed` run row with the label and 0, 2 or 0 matches; target tables unchanged after an earlier successful refresh | End-to-end CLI test |
| E05-REQ-21, -22 | Activities with a project and a mapped status: two of an out-of-root type, one without type; others without a project or with an unmapped status | One line per type with counts 2 and 1; the others not counted; no key, id, name or label of an activity or project in the lines | End-to-end CLI test |
| INV-8 | Refresh with one root, then with the defaults | Records of the first run keep their keys and none is soft-deleted | End-to-end CLI test |
| SC-1 | Local Paris 1 copy, default setting | The reported internal-call activity and its project are live in the target tables; the type exclusion lines list the types still left out | Manual, person |
| INV-5 | Whole suite | Lint, `mypy --strict`, tests, stub and Paris 1 plugins green | CI |

Verify: after a `coa refresh` with `paris1` and the default setting on a local copy of Paris 1's Oscar, the reported internal-call activity and its project are in the target tables, and the log names each activity type still left out with its count.

## References

- parent — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-acceptance-fixes/epic-acceptance-fixes.md, sections Requirements, Done when, Notes
- architecture — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/arch-epic-paris1-plugin/arch-epic-paris1-plugin.md, sections Story seam contracts (Settings, Scope), Component and state flows (Failure paths), AD-29, AD-35, as amended by E05-REQ-13 to E05-REQ-22

## Notes

- Decision (2026-12-23): The keys of the reported activity and project stay out of the repository (INV-4); the maintainer holds them for the local check.
- Decision (2026-12-23): A configuration error here is a `coa_paris1` settings error as E03 defines it: exit 1 with a `failed` run row, not exit 2.
- Decision (2026-12-23): Activity types that share a label are counted together, since the log carries labels only.
- Decision (2026-12-23): Risk medium. A wrong root brings out-of-scope activities into the graph; correcting the setting soft-deletes them at the next refresh.

---
epic: epic-paris1-plugin
date: 2026-12-16
verdict: accepted
criteria: declared
headless: false
---

# Retrospective: Paris 1 plugin and proof of no institution logic

## Epic summary

- **Epic:** [epic-paris1-plugin.md](epic-paris1-plugin.md) (E03). Criteria declared: 24 requirements, `Done when`, OKRs SC-1 to SC-3.
- **Tickets (build order):**
  - 3.1 — Paris 1 projects, fundings and files reach the target tables — `done`.
  - 3.2 — Paris 1 people and organisations reach the target tables, and Paris 1 runs for real — `done`.
- **Unfinished tickets:** none. **Tickets at `built`:** none.
- **Ranges** (both plans squash-merged on `dev-main`; baselines on `HEAD`'s history):
  - 3.1: `5bdfd65..908993f` — one commit, `908993f` (#17). 17 files, +1153 / −4.
  - 3.2: `908993f..888e6b9` — one commit, `888e6b9` (#18). 14 files, +983 / −30. Range cut at `888e6b9`: later commits (#19 to #22) belong to the brief and epic 4.
- **Trace:** clean. All 24 E03 requirements covered, no dangling covers, no covers drift, both plan links present. The epic file declares no OKR or INV ids in machine form (`declared_okrs` and `declared_invariants` empty); OKRs and invariants sit in the epic prose and ticket frontmatter.
- **Evidence inventory:**
  - Read: epic file, both story files, both plans (frozen intent, Design and Implementation Notes, Review Triage Log), commit messages, CI runs for #17/#18 and `dev-main`.
  - Companions [paris1-mapping.md](paris1-mapping.md) and [arch-epic-paris1-plugin.md](arch-epic-paris1-plugin/arch-epic-paris1-plugin.md): opened only for sections the findings cite.
  - Run folders: none (`arch-epic-paris1-plugin/` is a companion, not a run).
  - Previous retrospective: none — no epic of this initiative has a retrospective file.
  - Session logs: not available. Process-lesson analysis from session logs is skipped; process lessons below come from the plans and commits only.
  - Real-data evidence (SC-1, SC-2, risk checks): only the maintainer's notes in the plans; by design (INV-4) no counts or logs from the Paris 1 Oscar copy are in the repository.

## Findings

Sources: the aggregate views below were derived inline from the two `git_evidence.py` ranges and the current files (no dependency-graph tool was run; narrowed scope). The diff-scope review ran `bmad-review` with the adversarial, edge-case and verification-gap lenses over `git diff 5bdfd65..888e6b9 -- src institutions tests .github pyproject.toml`. Every finding kept below was re-checked against the source; dropped findings are listed at the end of this section.

### Spec-to-implementation reconciliation

- **F1 — SC-2 is only partly shown on real data.** `Done when` asks that a later refresh pick up "a creation, an update and a hard delete made in Oscar". The 3.2 plan records one activity update counted; "the create and delete, and the risk check, were waived by the maintainer (2026-12-16)" ([3.2 plan, Implementation Notes](tickets/story-paris-1-people-and-organisations-reach-the-target-tables-and-plan.md)). The Paris 1 tests have no changed-data rerun either: [test_refresh.py](../../../../tests/institutions/paris1/test_refresh.py) only checks an unchanged rerun (`test_paris1_refresh_end_to_end_and_idempotent`). Generic create/update/delete pickup was built and tested with the stub in E02 (story 2.2). Disposition: **accept** — the maintainer accepted the waiver at retrospective time (see Acceptance verdict). Lesson: settle waivers of `Done when` checks in the epic file before the ticket is marked done, not only in a plan note.
- **F2 — Story 3.2's risk check was waived.** The 3.2 story Note asks to compare person and organisation counts with a read-only count on the Oscar copy; the plan records it as waived (same source). Story 3.1's equivalent check ran and matched. Disposition: **accept**, recorded so later retros do not re-flag it.
- **F3 — Root type default drifted from the spec.** Code: `DEFAULT_ROOT_ACTIVITY_TYPE = "Subventions"` ([mapping.py](../../../../institutions/paris1/src/coa_paris1/mapping.py)). The user decision in the [3.1 plan](tickets/story-paris-1-projects-fundings-and-files-reach-the-target-tables-plan.md) amends AD-29, but the epic Notes (`default Subvention`), the tech design settings table ([arch-epic-paris1-plugin.md:100](arch-epic-paris1-plugin/arch-epic-paris1-plugin.md)) and the 3.1 story requirement still say `Subvention`. Disposition: **fix now** (spec reconciliation).
- **F4 — Zero planned hours when none were entered.** Oscar's `WorkPackagePerson::$duration` is `nullable=false`, default `0` (Oscar `module/Oscar/src/Oscar/Entity/WorkPackagePerson.php:44-46`). The plugin writes `planned_hours=Decimal(row.duration).quantize(_CENT)` ([plugin.py:495](../../../../institutions/paris1/src/coa_paris1/plugin.py)), so "not entered" becomes `0.00`. E03-REQ-15 says "`duration` as planned hours" and does not address the default. Disposition: **decide** — map `0` to null, or record that `0` means zero (open question).
- **F5 — Project dates use activities whose funding dates are nulled.** `_projects` takes min/max dates over every in-scope activity ([plugin.py:168](../../../../institutions/paris1/src/coa_paris1/plugin.py)); `_fundings` keeps dates only for the seven statuses of E03-REQ-09. A refused or deposited activity therefore widens the project span while its own funding shows no dates. This matches E03-REQ-07 as written ("its in-scope activities"). Disposition: **accept** as specified; raised as an open question for the CDB consumer.
- **F6 — Discipline split rests on an unconfirmed label form.** AD-36 carries an `[ASSUMPTION: the build checks the Paris 1 label form ...]` ([arch-epic-paris1-plugin.md:267](arch-epic-paris1-plugin/arch-epic-paris1-plugin.md)). The regex accepts only an ASCII hyphen separator ([mapping.py:131](../../../../institutions/paris1/src/coa_paris1/mapping.py)). The 3.1 plan states the form `<CODE> - <text>` but records no check against real labels. Subjects are deduplicated by discipline id, not by split value ([plugin.py:622](../../../../institutions/paris1/src/coa_paris1/plugin.py)). Disposition: **defer** — confirm on the next real-data run.

### Duplication map

- **F7 — Two query styles for "rows of in-scope activities".** Story 3.2 added `_live`/`_where_in` with batching ([plugin.py](../../../../institutions/paris1/src/coa_paris1/plugin.py)); story 3.1's `_file_versions` and `_in_scope` keep inline `IN` lists. The 3.1 review rejected the batching concern as false for Paris 1 volumes (3.1 plan, Review Triage Log #1), and 3.2 then built the batch helper without retrofitting 3.1. The activity-to-project map `{a.id: a.project_id ...}` is rebuilt in four functions ([plugin.py:342, 375, 505](../../../../institutions/paris1/src/coa_paris1/plugin.py) and `_merged_participations`). Disposition: **defer** — low risk at Paris 1 volume; fold into the next touch of `plugin.py`.

### God-class / size growth

- **F8 — `plugin.py` is 641 lines after the epic** (+241 in 3.1, +400 net in 3.2). One class plus module functions, one concern per function; legitimately large, not a god class. Disposition: **accept**. If a third story touches it, split links (3.2) from activity records (3.1) into two modules.

### Architecture delta

- Clean. `coa_paris1` imports only `coa.oscar`, `coa.plugins`, `coa.target` (AD-28). `src/coa` changes are three nullable read-model columns and a neutral docstring; `grep -i paris src/coa` finds only the `Europe/Paris` timezone default, which predates this epic. The SC-3 guard [test_no_institution_in_coa.py](../../../../tests/institutions/paris1/test_no_institution_in_coa.py) checks names and labels only, not numeric status codes (**accept**; noted as a limit).

### Pattern divergence

- **F9 — Settings value not normalised.** `_not_blank` rejects blanks but returns the value unstripped ([settings.py:19](../../../../institutions/paris1/src/coa_paris1/settings.py)); the lookup is exact. `COA_PARIS1_ROOT_ACTIVITY_TYPE="Subventions "` fails every refresh with "matches 0 activitytype rows". Identifiers and acronyms are trimmed elsewhere (AD-37). Disposition: **fix now** (one line).

### Verification gaps (bmad-review, verification-gap lens)

- **F10 — `confidential=True` never tested.** Fixture documents have `private` null or false only; [test_mapping.py:299](../../../../tests/institutions/paris1/test_mapping.py) asserts `False` on both. A regression that hardcodes `False` would pass. Disposition: **fix now** — the flag is what marks a contract file as confidential in the graph.
- **F11 — Paris 1 change pickup untested.** See F1. A changed-fixture rerun (status 101 → 220, a work package to status 0, an `activityperson` link removed) would prove deletes cascade through the person and organisation closure. Disposition: **fix now** — this is the in-repo substitute for the waived real-data create/delete.
- **F12 — Mapping tables only partly pinned.** Two of ten organisation role labels and two of four currencies are exercised; only three status pairs pin the project status order ([test_mapping.py:186-213, 466-483](../../../../tests/institutions/paris1/test_mapping.py)). Disposition: **defer** — add table-equality tests written from the companion.
- **F13 — Multi-batch path and tail-into-cycle path never run.** No test sets `_BATCH` low; no cycle test has a lower-id organisation leading into the cycle. Code reads correct in both. Disposition: **defer**.

### Edge cases (bmad-review, edge-case and adversarial lenses)

- **F14 — Low-risk input hardening.** Whitespace-only `fullname` beats `shortname` (`name=o.fullname or o.shortname`); a legacy (status 0) `activitytype` sharing the root label raises `RootActivityTypeError`; an amount without a currency is dropped without a log line; `NaN`/`Infinity` in `activity.amount` (a `Double` column) would fail quantize. None was seen on the real Paris 1 run (succeeded, 3.2 plan). Disposition: **defer**.
- **F15 — CI install job never calls the factory.** The `paris1-install` job checks only that the entry point resolves ([ci.yml](../../../../.github/workflows/ci.yml)). Disposition: **defer** — add `create_plugin()` to the smoke command.

### Dropped after verification

- Dangling `person_id`/`organization_id`/`parent_id`/`roleobj_id` failing the snapshot: Oscar maps these as Doctrine `ManyToOne` join columns (e.g. `ActivityPerson.php:25-37`) and the fixture schema mirrors the foreign keys ([oscar_schema.sql:169-203](../../../../tests/fixtures/oscar_schema.sql)); cannot occur.
- "Spine refresh interval not recorded": recorded in `888e6b9` (Operational envelope: 30 s; open question deleted). The reviewer saw only the code paths of the diff.
- Organisation roles not merged per project: intended — AD-30 keys them per `activityorganization` row.
- `_in_scope` loads excluded activities as ORM objects: real full refresh took 14.4 s; no action.


## Behavior verification

- `uv run pytest`: 342 passed (2026-12-16, on `5aa8283`). `ruff check`, `ruff format --check`, `mypy`: clean.
- CI on `888e6b9` (#18 merge) and on the current `dev-main` head: green, including the `paris1-install` job.
- End-to-end `coa refresh` with `paris1` and `stub` on synthetic fixtures runs in the test suite (`tests/institutions/paris1/test_refresh.py`).
- Not exercised by this retrospective: any run against a Paris 1 Oscar copy. The only real-data evidence is the maintainer's note in the 3.2 plan: first full refresh `succeeded` in all seven tables in 14.4 s; unchanged rerun counted zero changes; one activity update counted. Creation and deletion pickup on real data was not exercised (F1).
- SC-1's "visible in the graph through CDB" is outside this epic (Boundaries: CDB touch point); not checked.

## Previous-retro follow-through

Nothing to follow through on: no previous retrospective file exists for this initiative.

## Action items

Proposed, not applied. Owner: maintainer unless stated.

1. **Spec reconciliation (F3)** — change the root default to `Subventions` in the epic Notes, the tech design settings table and the 3.1 story requirement. Owner: Sofia (`bmad-agent-po`), confirmed by the maintainer.
2. **Decide F4** — whether `workpackageperson.duration = 0` maps to null planned hours; then a one-line change in `_work_package_participations` plus a fixture row, or a note in AD-31.
3. **Test: Paris 1 change pickup (F11)** — a changed-fixture rerun in `test_refresh.py` asserting created, updated and deleted counts across funding, participation, person and organisation.
4. **Test: confidential document (F10)** — one fixture document with `private = true`, asserted `confidential is True`.
5. **Fix F9** — `return value.strip()` in `Paris1Settings._not_blank`.
6. **Confirm F6** — check the Paris 1 discipline label forms (separator, code-only labels) on the next real-data run; widen the regex if needed and close the AD-36 assumption.
7. **Process lesson (F1, F2)** — when a HITL `Done when` check is waived, record the waiver in the epic file's Notes before marking the ticket done, so the epic's criteria and its record agree.
8. **Process lesson (review depth)** — both stories were `risk: high` and ran only the pinned `quick` review lens. The full lenses here found F4, F10 and F11, which the quick pass missed. Run the full review on high-risk stories.

Items 3 to 6 are small enough for one quick build. Deferred findings F7, F12 to F15 carry their context above.

## Decision records

One decision passed the test: the merged participation key `oscar:participation:<project>:<person>:<role>`, with no activity id (AD-30, AD-31; [3.2 plan](tickets/story-paris-1-people-and-organisations-reach-the-target-tables-and-plan.md), commit `888e6b9`). Changing it would delete and recreate every merged participation (INV-8). Proposed as `institutions/paris1/adr-merged-participation-key.md`. **Not approved** — the maintainer judged the tech design's AD-30 sufficient. No file written.

No other decision passed: the root label default, the work package dates and the refresh interval are settings or values that change without a data migration.

## Acceptance verdict

**Accepted** — human decision (maintainer, 2026-12-16), overriding the machine verdict. Criteria: declared.

- **Machine verdict: rejected.** One `Done when` item is not met on the evidence: a later refresh against the Paris 1 Oscar copy picking up a creation and a hard delete (F1). Only an update was shown; the maintainer waived the rest in the 3.2 plan. No Paris 1 test covers changed-data pickup (F11).
- **Met:** all 24 requirements traced and covered (`tickets.py trace` clean); first full real refresh `succeeded` in all seven tables (SC-1, intermediate database side); refresh duration measured (14.4 s) and the spine gives 30 s as the shortest interval; CI runs `stub` and `paris1` green on PostgreSQL 16 and 18 and the SC-3 guard passes (SC-3, INV-5); fixtures are synthetic (INV-4).
- **Override:** the maintainer accepts the waiver of the real-data create/delete check, relying on E02's tested generic pickup. The proposed fixes and tests in Action items stay proposed; they are not conditions of this verdict.
- No unfinished tickets.

## Open questions

- F4: does `workpackageperson.duration = 0` mean "zero hours" or "not entered"? The answer decides whether planned hours become null.
- F5: should refused, deposited or abandoned activities widen a project's dates, as E03-REQ-07 now says? CDB consumers of project dates can answer.
- F6: what separators and code-only forms do Paris 1's discipline labels actually use? Not checked against real data in the evidence.

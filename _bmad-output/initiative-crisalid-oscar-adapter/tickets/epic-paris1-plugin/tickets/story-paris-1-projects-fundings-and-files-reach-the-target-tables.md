---
id: 1
type: story
title: "Paris 1 projects, fundings and files reach the target tables"
parent: epic-paris1-plugin
covers: [E03-REQ-01, E03-REQ-02, E03-REQ-03, E03-REQ-04, E03-REQ-05, E03-REQ-06, E03-REQ-07, E03-REQ-08, E03-REQ-09, E03-REQ-10, E03-REQ-11, E03-REQ-20, E03-REQ-21, E03-REQ-22, E03-REQ-24]
okrs: [SC-3]
invariants: [INV-1, INV-4, INV-5, INV-6, INV-8]
context: [_bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/arch-epic-paris1-plugin/arch-epic-paris1-plugin.md, _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/paris1-mapping.md, _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md]
after: [epic-oscar-reading-and-refresh]
refined: true
hitl: true
risk: high
---

# Paris 1 projects, fundings and files reach the target tables

## Description

`coa_paris1` installs from `institutions/paris1/` and registers as `paris1`. It turns Paris 1's in-scope activities into projects, fundings and file versions, and CI runs the stub and Paris 1 refreshes side by side. Story 3.2 builds on this plugin and its fixtures. A person reads the Oscar currency labels from a local Oscar copy, read only, to fill the currency table. Only the labels enter the repository.

## Requirements

- **E03-REQ-01 — Plugin package:** `coa_paris1` shall install from `institutions/paris1/` as distribution `coa-paris1` with entry point `paris1` in group `coa.institutions`.
- **AD-28 — Install groups:** The root `pyproject.toml` shall list `coa-paris1` as a path dependency in the `dev` group and in a `paris1` group.
- **AD-28 — Imports from coa:** `coa_paris1` shall import from `coa` only `coa.oscar`, `coa.target` records and vocabularies, and `coa.plugins`.
- **AD-28 — No Paris 1 in coa (SC-3):** No module under `src/coa/` shall import `coa_paris1` or name a Paris 1 value.
- **AD-28 — Test location:** The Paris 1 tests shall live in `tests/institutions/paris1/` and use the shared fixtures of `tests/conftest.py`.
- **AD-29 — Root type setting:** `create_plugin()` shall read `COA_PARIS1_ROOT_ACTIVITY_TYPE`, default `Subvention`, through `Paris1Settings`.
- **AD-35 — One setting:** `Paris1Settings` shall hold no setting other than `COA_PARIS1_ROOT_ACTIVITY_TYPE`.
- **AD-35 — Tables as code:** `coa_paris1` shall hold the status, role, identifier and currency tables as constants.
- **Invalid setting:** IF a `COA_PARIS1_*` setting is invalid, THEN `coa refresh` shall exit with code 1 and a `failed` run row.
- **AD-29 — Root type not unique:** IF zero or several `activitytype` rows carry the root label, THEN `transform` shall raise an error naming the label.
- **E03-REQ-02 — Type scope:** `coa_paris1` shall take only activities whose type is the root type or lies inside its `lft`/`rgt` interval.
- **E03-REQ-03 — Status scope:** `coa_paris1` shall take only activities whose status is one of the 14 statuses of the companion's status table.
- **E03-REQ-04 — No project:** `coa_paris1` shall leave out activities whose `project_id` is null.
- **AD-29 — Unmapped status log:** WHEN an in-type activity with a project has a status neither mapped nor excluded, `coa_paris1` shall log that code once with its count.
- **AD-29 — Null status log:** `coa_paris1` shall log a null activity status as `null`.
- **E03-REQ-05 — Projects:** `coa_paris1` shall return one project record per Oscar project with an in-scope activity, keyed `oscar:project:<id>`.
- **E03-REQ-05 — Project name:** `coa_paris1` shall set a project's `name` from `project.label`.
- **E03-REQ-05 — Project acronym:** `coa_paris1` shall set a project's `acronym` to the trimmed Oscar acronym, null when empty.
- **E03-REQ-06 — Project status:** `coa_paris1` shall give a project the highest mapped status of its in-scope activities, in the companion's order.
- **E03-REQ-06 — Project status label:** `coa_paris1` shall set `source_status_label` to the Oscar label of the lowest status code giving the project's status.
- **E03-REQ-07 — Project dates:** `coa_paris1` shall set a project's dates to the earliest non-null `datestart` and latest non-null `dateend` of its in-scope activities.
- **E03-REQ-20 — Subjects:** `coa_paris1` shall give a project one `erc` subject per distinct discipline of the project and its in-scope activities.
- **AD-36 — Discipline split:** `coa_paris1` shall split a discipline label into a leading ERC code and the rest as label.
- **AD-36 — No code:** IF a discipline label has no leading ERC code, THEN `coa_paris1` shall set `code` to null and `label` to the whole label.
- **AD-36 — Code only:** IF nothing follows the ERC code, THEN `coa_paris1` shall set `label` to the whole Oscar label.
- **E03-REQ-08 — Fundings:** `coa_paris1` shall return one funding record per in-scope activity, keyed `oscar:activity:<id>`, under the activity's project.
- **E03-REQ-08 — Funding status:** `coa_paris1` shall set a funding's status from the companion's status table.
- **E03-REQ-08 — Funding status label:** `coa_paris1` shall set a funding's `source_status_label` to the Oscar status label.
- **E03-REQ-09 — Funding dates:** `coa_paris1` shall set funding start and end dates only for statuses 101, 106, 109, 110, 200, 201 and 275.
- **E03-REQ-10 — Funding amount:** `coa_paris1` shall set `amount` to `activity.amount` rounded half-even to two decimals.
- **AD-33 — Currency code:** `coa_paris1` shall set `currency` to the ISO 4217 code its fixed table gives for the activity's `currency.label`.
- **AD-33 — Unmapped currency:** IF the activity's currency label is not in the table, THEN `coa_paris1` shall set `amount` and `currency` to null.
- **AD-33 — Unmapped currency log:** `coa_paris1` shall log each unmapped currency label once with its count.
- **AD-33 — No currency:** IF an activity has an amount and no currency, THEN `coa_paris1` shall set `amount` and `currency` to null.
- **E03-REQ-11 — Funding identifier:** `coa_paris1` shall give a funding `activity.oscarnum` as its only identifier, of type `local`.
- **AD-37 — Empty identifier:** IF an identifier value is null or empty after trimming, THEN `coa_paris1` shall leave that identifier out.
- **E03-REQ-21 — File versions:** `coa_paris1` shall return one file version, keyed `oscar:contractdocument:<id>`, per local, non-deleted document of an in-scope activity.
- **AD-34 — Local, not deleted:** `coa_paris1` shall leave out documents whose `location` is `url` or whose `status` is 5.
- **AD-34 — All types:** `coa_paris1` shall keep documents of every document type.
- **AD-34 — Drafts:** `coa_paris1` shall keep draft documents (`status` 3).
- **E03-REQ-21 — Document type id:** `coa_paris1` shall set `source_document_type_id` to the `typedocument_id` as text.
- **E03-REQ-21 — Document type label:** `coa_paris1` shall set `source_document_type_label` to the `typedocument.label`.
- **E03-REQ-22 — Confidential:** `coa_paris1` shall set `confidential` from `contractdocument.private`, with null read as `false`.
- **AD-20 — Snapshot order:** `coa_paris1` shall return the records of each kind sorted by `source_key`.
- **E03-REQ-24 — Two plugins in CI (SC-3):** CI shall run an end-to-end `coa refresh` with `stub` and with `paris1` on PostgreSQL 16 and 18 on every change.
- **AD-28 — Lint:** CI shall run ruff over `institutions/`.
- **AD-28 — Types:** CI shall run `mypy --strict` over `institutions/paris1/src`.

## Invariants & Boundaries

- Binding invariants: `INV-1` (Oscar read only), `INV-4` (code, not data), `INV-5` (generic common code), `INV-6` (private logic without fork), `INV-8` (stable identity)
- Must not change: the target schema, `TARGET_MODEL_VERSION`, `coa refresh` behaviour, and the stub plugin's records.
- Out of this story: work packages, participations, organisation roles, persons, organisations and the three organisation identifier columns (story 3.2).
- Out of this story: runs against a real Paris 1 Oscar copy (story 3.2).

## Verification

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E03-REQ-01, AD-28 | `uv sync`; `load_plugin("paris1")` | The plugin loads; `uv sync --no-dev --group paris1` installs it | Unit test, CI |
| AD-28 (SC-3) | Search `src/coa/` | No `coa_paris1` import, no Paris 1 label | Unit test or CI check |
| E03-REQ-02 to -04 | Fixture activities: root type, child type, other type, each mapped and excluded status, null status, no project | Only root-subtree, mapped-status activities with a project become fundings; one log line per status neither mapped nor excluded, with its count; none for the six excluded statuses | Unit test |
| AD-29, invalid setting | Root label missing; root label on two types; an invalid `COA_PARIS1_*` value | `coa refresh` exits 1; `failed` run row names the label; schema `coa` unchanged | CLI test |
| E03-REQ-05 to -07 | One project with activities in statuses 200 and 101, different dates, an empty acronym | One project, `ongoing`, label "Actif", earliest start, latest end, null acronym | Unit test |
| E03-REQ-20, AD-36 | Same discipline on project and activity; a label without a code | One `erc` subject for the shared one; the other has null code and the whole label | Unit test |
| E03-REQ-08 to -11 | Activities in status 103 and 106 with amount, `oscarnum` and mapped currency | Fundings `requested` with no dates and `granted` with dates; amount to two decimals; ISO currency; one `local` identifier | Unit test |
| AD-33 | Unmapped currency label; amount without currency | Amount and currency null; one log line per label with its count; refresh succeeds | Unit test |
| E03-REQ-21, -22, AD-34 | Documents: local published, local draft, URL, deleted (5), `private` null | File versions for the published and draft ones only; `confidential` false; type id and label set | Unit test |
| INV-8 | Two refreshes on unchanged fixtures | Second run counts zero created, updated or deleted | End-to-end CLI test |
| E03-REQ-24 (SC-3) | Pull request | Stub and paris1 end-to-end refreshes green on PostgreSQL 16 and 18 | CI |

Verify: with `COA_INSTITUTION=paris1` on the synthetic Paris 1 fixtures, `uv run pytest` shows a `succeeded` run whose counts match one project per in-scope Oscar project, one funding per in-scope activity and one file version per kept document.

## References

- parent — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/epic-paris1-plugin.md, sections Requirements, Done when, Notes
- mapping — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/paris1-mapping.md, sections Activity status, Identifiers, Keys
- architecture — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/arch-epic-paris1-plugin/arch-epic-paris1-plugin.md, sections Story seam contracts, Component and state flows, AD-28, AD-29, AD-30, AD-33, AD-34, AD-35, AD-36, AD-37
- architecture — _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md, sections AD-20, AD-21, AD-23, AD-27

## Notes

- Decision (2026-12-15): Risk high: a wrong scope or status rule puts wrong projects and fundings in the graph, and this story is the tracer for the whole plugin. Check beyond the criteria: compare in-scope counts per status against a read-only count on the local Oscar copy, kept out of the repository.
- Open question: Which currency labels Paris 1's Oscar holds. The person reads them read only from a local Oscar copy during the build; only the labels enter the repository (tech design Open questions).
- Open question: The Paris 1 discipline label form, for example `SH1 ...`, which the build checks against the wiki before fixing the split (AD-36 assumption).

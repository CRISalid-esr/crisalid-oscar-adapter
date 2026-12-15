---
title: 'Paris 1 projects, fundings and files reach the target tables'
type: feature
ticket: '1'
created: '2026-12-15'
status: built
baseline_revision: '5bdfd65371152c0d6d8b076f44ab33cc109f74a7'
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
  - _bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh/arch-epic-oscar-reading-and-refresh.md
---

<frozen-after-approval reason="human-owned intent — do not modify unless human renegotiates">

## Intent

**Traces:** E03-REQ-01, E03-REQ-02, E03-REQ-03, E03-REQ-04, E03-REQ-05, E03-REQ-06, E03-REQ-07, E03-REQ-08, E03-REQ-09, E03-REQ-10, E03-REQ-11, E03-REQ-20, E03-REQ-21, E03-REQ-22, E03-REQ-24; SC-3; INV-1, INV-4, INV-5, INV-6, INV-8; AD-20, AD-28, AD-29, AD-33, AD-34, AD-35, AD-36, AD-37

**Problem:** No institution plugin maps Paris 1's Oscar; only the test stub exists, so Paris 1 projects cannot reach the intermediate database and nothing proves `coa` stays institution-free with two plugins.

**Approach:** Add package `coa_paris1` in `institutions/paris1/` (entry point `paris1`) whose `transform` scopes activities (root-type subtree, 14 mapped statuses, project not null) and returns projects, fundings and file versions per the companion tables; test it on synthetic Paris 1 fixtures and run it end to end in CI beside the stub.

## Boundaries & Constraints

**Always:** INV-1 (read only through the given session), INV-4 (synthetic fixtures; only Oscar reference labels in code), INV-5 (nothing in `src/coa/` imports `coa_paris1` or names a Paris 1 value), INV-6 (loads through `coa.institutions`), INV-8 (keys `oscar:project:<id>`, `oscar:activity:<id>`, `oscar:contractdocument:<id>`). `coa_paris1` imports from `coa` only `coa.oscar`, `coa.target` records/vocab, `coa.plugins`. Status, currency, funding-date and project-status-order tables are constants (AD-35); `Paris1Settings` holds only `COA_PARIS1_ROOT_ACTIVITY_TYPE`, read in `create_plugin()`. Each record kind is returned sorted by `source_key` (AD-20). Currency table: `Euro`→`EUR`, `Dollars`→`USD`, `Livre`→`GBP`, `Yens`→`JPY` (labels read read-only from the local Oscar copy).

**Decision (2026-12-15, user):** `COA_PARIS1_ROOT_ACTIVITY_TYPE` defaults to `Subventions`, the root type label in Paris 1's Oscar. This amends the ticket's and AD-29's `Subvention` default.

**Never:** work packages, participations, organisation roles, persons, organisations, the three `Organization` identifier columns or `tests/fixtures/oscar_schema.sql` changes (story 3.2); runs against the real Oscar copy in tests or CI (story 3.2); any change to the target schema, `TARGET_MODEL_VERSION`, `coa refresh` behaviour or the stub's records; any write to Oscar or its source checkout; real Oscar data in the repository; reading `activity.numbers`, `activitydate` or `projectpartner`.

## I/O & Edge-Case Matrix

| ID | Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----|----------|--------------|---------------------------|----------------|
| E03-REQ-02..04 | Scope | Activities: root type, child type, other type; each mapped and excluded status; null status; null project | Only root-subtree, mapped-status activities with a project become fundings | One log line per in-subtree, with-project status neither mapped nor excluded (null as `null`) with its count; none for the six excluded |
| AD-29 | Root type not unique | Root label on 0 or 2 types | `coa refresh` exits 1, `failed` run row whose error names the label; schema `coa` unchanged | raise in `transform` |
| AD-29 | Invalid setting | `COA_PARIS1_ROOT_ACTIVITY_TYPE` blank | exit 1, `failed` run row | settings error in factory |
| E03-REQ-05..07 | Project | One project, activities in 200 and 101, different dates, acronym `"  "` | One project `ongoing`, label `Actif`, earliest start, latest end, acronym null, name = `project.label` | — |
| E03-REQ-20, AD-36 | Subjects | Same discipline on project and activity; `SH1_10 - Label`; `SH2` alone; `Libre` | One `erc` subject per distinct discipline: (`SH1_10`, `Label`); (`SH2`, `SH2`); (null, `Libre`) | — |
| E03-REQ-08..11, AD-37 | Fundings | Status 103 and 106, amount `1234.565`, `oscarnum` set, Euro; a blank `oscarnum` | `requested` no dates; `granted` with dates; amount `1234.56`; `EUR`; one `local` identifier, none when blank | — |
| AD-33 | Currency | Unmapped label; amount without currency | amount and currency null; one log line per unmapped label with count | refresh succeeds |
| E03-REQ-21, -22, AD-34 | Files | Local published, local draft (3), URL, deleted (5), `private` null | File versions for published and draft only; `confidential` false; type id text and label | — |
| INV-8 | Idempotence | Two refreshes, unchanged fixtures | Second run: zero created, updated, deleted | — |

</frozen-after-approval>

## Code Map

- `tests/plugins/stub/` -- packaging and plugin pattern to copy (`pyproject.toml`, `create_plugin`, `_required_key`). Do not change.
- `pyproject.toml` -- `dev` group + `tool.uv.sources` path dependency; mypy `files`/`mypy_path`; ruff already lints `.` (covers `institutions/`).
- `src/coa/plugins/__init__.py` -- `TargetSnapshot`, `InstitutionPlugin`, `load_plugin`.
- `src/coa/oscar/model.py` -- `Activity` (`status`, `amount: float`, `currency`, `disciplines`, `activitytype`), `ActivityType` (`lft`, `rgt`), `Project` (`disciplines`), `ContractDocument` (`grant_id`, `location`, `status`, `private`, `typedocument`). Read only; no new columns.
- `src/coa/target/records.py`, `vocab.py` -- `ProjectRecord`, `FundingRecord`, `FileVersionRecord`, `Identifier`, `Subject`, `ProjectStatus`, `FundingStatus`, `SubjectScheme.ERC`, `FundingIdentifierType.LOCAL`.
- `src/coa/cli.py:278-297` -- factory and `transform` run inside `try`: any exception → exit 1, `failed` row. structlog JSON to stdout with `run_id` from contextvars; tests assert every stdout line is JSON.
- `src/coa/sync/settings.py:13` -- docstring example `oscar-paris1`: reword to a neutral example so the SC-3 check can forbid `paris1` in `src/coa/`.
- `tests/conftest.py` -- `oscar_db` (`execute`, `settings()`), `target_db`. Reuse.
- `tests/integration/test_cli_refresh.py` -- `env` fixture, `_run()`, run-row helpers; pattern for the Paris 1 end-to-end test (copy what is needed, do not import privates across files).
- `.github/workflows/ci.yml` -- one matrix job (PG 16, 18) running ruff, mypy, pytest.

## Tasks & Acceptance

**Execution:**
- [x] `institutions/paris1/pyproject.toml` -- distribution `coa-paris1`, `dependencies = []`, `uv_build`, entry point `paris1 = "coa_paris1:create_plugin"` -- AD-28.
- [x] `institutions/paris1/src/coa_paris1/` (`__init__.py`, `py.typed`, `settings.py`, `mapping.py`, `plugin.py`) -- `Paris1Settings` (prefix `COA_PARIS1_`, `.env`, `extra="ignore"`, non-blank `root_activity_type`); constants; `Paris1Plugin.transform`; `RootActivityTypeError`; logs via structlog -- E03-REQ-01..11, -20..22.
- [x] `pyproject.toml`, `uv.lock` -- add `coa-paris1` to `dev` and new `paris1` group, path source (editable); mypy `files` + `mypy_path` add `institutions/paris1/src`; `uv lock`.
- [x] `src/coa/sync/settings.py` -- neutral `source_system` docstring example.
- [x] `tests/institutions/__init__.py`, `tests/institutions/paris1/__init__.py`, `paris1_rows.sql` -- synthetic rows covering every matrix row (activity type tree with root, child, other; duplicate-label variant inserted per test).
- [x] `tests/institutions/paris1/test_mapping.py` -- `transform` on `oscar_db` + `oscar_session`, `structlog.testing.capture_logs` for log rows; one test per matrix row; discipline parser unit cases; sort order.
- [x] `tests/institutions/paris1/test_refresh.py` -- `load_plugin("paris1")`; `coa refresh` with `COA_INSTITUTION=paris1` succeeds with expected counts; second run zero changes; root label missing / duplicated / blank setting → exit 1, `failed`, no `coa` rows.
- [x] `tests/institutions/paris1/test_no_institution_in_coa.py` -- no file in `src/coa/` contains `coa_paris1`, `paris1`, the root default label, or any status/currency label of `coa_paris1.mapping` (word match) -- SC-3.
- [x] `.github/workflows/ci.yml` -- new job: `uv sync --locked --no-dev --group paris1` then load the `paris1` entry point -- AD-28.

**Acceptance Criteria:**
- E03-REQ-01: WHEN `uv sync --no-dev --group paris1` runs, the system shall install `coa_paris1` and `load_plugin("paris1")` shall return its factory.
- SC-3: WHILE CI runs on a change, the system shall run end-to-end `coa refresh` with `stub` and `paris1` on PostgreSQL 16 and 18, ruff over `institutions/`, and `mypy --strict` over `institutions/paris1/src`.
- SC-3: The search of `src/coa/` shall find no `coa_paris1` import and no Paris 1 label.

## Design Notes

- Root subtree: `root.lft <= t.lft AND t.rgt <= root.rgt` (root included); resolve the root by exact `label`, count must be 1.
- Project status: rank `ongoing` > `awaiting_start` > `in_preparation` > `completed` > `aborted`; label = `STATUS[min(code for code in project codes if STATUS[code].project == best)].label`, from the constant table (labels match `Activity.php`).
- Discipline split (Paris 1 labels read `<CODE> - <text>`, e.g. `SH1_10 - ...`): `^([A-Z]{2}\d+(?:_\d+)?)(?:\s*-\s*(.*))?$`; empty rest → label is the whole label; no match → code null. Subjects deduped by discipline id, sorted by (code, label).
- Amount: `Decimal(str(amount)).quantize(Decimal("0.01"), ROUND_HALF_EVEN)`; null when currency missing or unmapped.
- Logs: `log.info("activities out of scope", status=<code|"null">, count=n)`, `log.warning("unmapped currency", label=..., count=n)` — codes and labels only, never activity content.

## Verification

**Commands:**
- `uv sync --locked` -- succeeds after `uv lock`.
- `uv run ruff check . && uv run ruff format --check .` -- clean.
- `uv run mypy` -- no errors, `institutions/paris1/src` included.
- `uv run pytest tests/institutions/paris1` -- all pass.
- `uv run pytest` -- full suite passes (stub refresh unchanged).
- `uv sync --locked --no-dev --group paris1 && uv run --no-sync python -c "from coa.plugins import load_plugin; load_plugin('paris1')"` then `uv sync --locked` -- loads.

**Manual checks (if no CLI):**
- Risk check (ticket Note), results kept out of the repository: run `transform` read only against the local Oscar copy and compare fundings per status with a read-only count of in-scope activities per status on that copy.

## Implementation Notes

- Package files: `settings.py`, `mapping.py` (tables, `split_discipline`), `plugin.py` (`Paris1Plugin`, `RootActivityTypeError`), `__init__.py` (`create_plugin`).
- A mapped currency on an activity without amount keeps its ISO code (amount null); the target `CHECK` allows it.
- Discipline label with a code and an empty rest (`SH2 - `) keeps the whole Oscar label as `label`.
- CI: new job `paris1-install` (no matrix) checks `uv sync --locked --no-dev --group paris1` and the entry point; the Paris 1 tests run in the existing PG 16/18 matrix job.
- Manual risk check against the local Oscar copy (2026-12-15, run by the maintainer; counts kept out of the repository): fundings per status match a read-only count of in-scope activities per status; no unexpected status logged; no unmapped currency. Project, funding and file version totals also match Oscar's own count. Risk check complete.

## Plan Change Log

## Review Triage Log

**Pass 1 (quick lens):** high 0, medium 0, low 3, false 2, maybe-false 0.

| # | Finding | Verdict | Route | Evidence |
|---|---------|---------|-------|----------|
| 1 | `_file_versions` IN list can exceed PostgreSQL's 65535 parameters | false | reject | The list holds only in-scope activity ids; Paris 1 has hundreds, orders of magnitude below the limit. |
| 2 | `_in_scope` loads `activity.numbers` despite the Never rule | low | patch | `select(Activity)` reads every mapped column; fixed with `defer(Activity.numbers)`. |
| 3 | SC-3 search misses `COA_PARIS1_`, the institution name and excluded status labels | low | patch | `(?!\w)` blocks `paris1_`; forbidden list built only from mapped labels. Widened the search. |
| 4 | URL fixture uses a URL as `location`, not Oscar's `'url'` | low | patch | `ContractDocument::LOCATION_URL = 'url'`; fixture now uses `'url'`. |
| 5 | Manual risk check not run; currency labels unchecked | false | reject | Currency labels were read read-only from the local copy during planning; the manual check is a verification step awaiting the user, not a code defect. |

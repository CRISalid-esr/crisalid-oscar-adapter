# Deferred work

- source_plan: `_bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-paris1-plugin/tickets/story-paris-1-people-and-organisations-reach-the-target-tables-and-plan.md`
  summary: Test settings read the developer's `.env`, so `tests/unit/test_open_document.py::test_unset_root_raises` fails when a local `.env` sets `COA_OSCAR_DOCUMENT_ROOT`.
  evidence: Fails with the local `.env` present, passes with it moved aside (2026-12-15); CI has no `.env`. Pre-existing, not caused by story 3.2.

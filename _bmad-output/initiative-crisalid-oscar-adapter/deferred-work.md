- source_plan: `_bmad-output/initiative-crisalid-oscar-adapter/tickets/epic-target-model/tickets/story-cdb-reads-the-coa-schema-and-nothing-else-plan.md`
  summary: Alembic env.py reflects every schema (include_schemas=True, no include_name filter), so autogenerate diffs will include public and stray objects.
  evidence: Harmless until story 1.2 adds the autogenerate no-diff test; noted on ticket 2.

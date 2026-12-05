# AGENTS.md

<!-- bmad:context -->
<!-- Verified 2026-12-05 against 16b44cd. Managed by bmad-project-context; edits inside this block are replaced on refresh. Keep anything you want preserved outside the markers. -->

## crisalid-oscar-adapter

Exposes institutions' Oscar research-project data for import into the CRISalid knowledge graph. Purpose, constraints and open questions: `docs/intent.md`. Planning output: `_bmad-output/`.

## Policy

- Start work only from a clean `dev-main`; on any other branch, stop and ask. Exception: a very quick build may continue on a feature branch created just for it.
- Never commit on `dev-main`. Create the story branch yourself before the first edit: `story-<epic>-<story>-<slug>` (e.g. `story-2-2-add-photo-upload`). Very quick builds may use a short descriptive name without the prefix.
- Local git only (branch, add, commit). Never `git push`, never create or merge PRs; the maintainer pushes and opens the PR every story requires.
- Never write to the Oscar database; it is read only.
- Never modify the Oscar source checkout; it is read-only.

## Where things are

- Oscar's data model: Oscar's source code is the reference, especially the Doctrine entities in `module/Oscar/src/Oscar/Entity/`. Read `AGENTS.local.md` (at the repo root, not committed) for the local checkout path and read Oscar from there. If the file or the path is missing, use https://git.unicaen.fr/open-source/oscar. Never guess a local path.

<!-- /bmad:context -->

### Setting up AGENTS.local.md

Create `AGENTS.local.md` at the repository root with your own path:

```markdown
# Local agent settings (not committed)

- Oscar source checkout: `/absolute/path/to/oscar`
```

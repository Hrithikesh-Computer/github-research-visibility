# Phase 10 — Persistent ingestion and integration

## Durable state model

The `ingestion-state` branch is the persistence boundary for the polling
collector. It stores only the collector's operational data under
`data/ingestion/` (event JSONL and cursor/checkpoint JSON). Application code and
state are kept on separate branches.

The scheduled/manual workflow:
1. Checks out the application revision.
2. Checks out `ingestion-state` into a separate directory.
3. Restores prior event history and checkpoints.
4. Runs the existing bounded reconciliation collector.
5. Copies the resulting state into the state checkout.
6. Commits only when there are changes.

The workflow uses a concurrency group to prevent overlapping scheduled/manual
writers. The GitHub Actions token requires repository Contents: write to
persist the state branch. Private repository reads remain disabled by default;
a separately authorized `GITHUB_REPOSITORY_READ_TOKEN` is only required if
the explicit private allowlist is later enabled.

## Recovery

The dedicated branch is versioned by Git commits. Phase 9 backup archives are
an additional recovery mechanism, not a substitute for state-branch persistence.
Restore into a clean working directory and inspect the state before replacing
the branch contents.

## Integration validation

A successful run must demonstrate:
- First run bootstraps events and checkpoints.
- Second run deduplicates already-seen events.
- A new commit advances the relevant checkpoint.
- An interrupted/failed run does not persist partial state.
- A subsequent run resumes from the last committed checkpoint.
- No private repository is scanned while private ingestion is disabled.

The workflow is not deployed until this pull request and its prerequisites
are merged. Its first real scheduled run and state-branch write remain
post-merge operational checks.

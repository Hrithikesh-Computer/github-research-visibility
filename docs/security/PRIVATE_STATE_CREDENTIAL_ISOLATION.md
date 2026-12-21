# Private-state credential isolation

## Decision

The private state repository remains the durable store. Until a cross-repository state writer exists, workflows in this repository may continue writing to it, but generation and persistence must be separate trust phases.

## Implemented workflow hardening

The following workflows now use checkout credentials without persisting them in Git configuration:

- `.github/workflows/media-production.yml`
- `.github/workflows/weekly-content-production.yml`
- `.github/workflows/engineering-knowledge.yml`
- `.github/workflows/end-to-end-pipeline.yml`

The private-state write token is no longer placed in a job-wide validation step. It is supplied only to the final state-persistence step, where Git performs an explicit one-command authenticated push. Generator, test, dependency-install, and rendering shell steps do not receive `STATE_TOKEN`.

The checkout action still receives the configured token as its checkout credential. `persist-credentials: false` prevents checkout from leaving that credential in the repository's Git configuration for subsequent commands. This is a reduction in exposure, not a substitute for a dedicated read-only token.

## Important limitations

1. The configured checkout token is still a write-capable secret if `STATE_REPOSITORY_WRITE_TOKEN` has write permission. Replace it with a read-only state token for checkout once a dedicated secret has been provisioned.
2. The final persistence step is still a code-execution boundary. Keep it minimal, do not run generators or install dependencies there, and do not expose untrusted artifacts as shell scripts.
3. GitHub Actions concurrency groups are repository-scoped. Identical group names in future extracted repositories will not serialize writes across repositories.
4. Before extracting any writer, implement a central state-writer workflow/service or partition state with tested optimistic concurrency. A new repository must not push directly to the shared state branch.
5. Ingestion still performs reconciliation and persistence in one workflow with retry-from-latest semantics. It requires a separate refactor and state reconciliation tests before its write path is changed.

## Next migration steps

- Provision `STATE_REPOSITORY_READ_TOKEN` with read-only access to the private state repository.
- Change the four checkout steps to use that read-only token.
- Introduce a single-writer protocol in the private state repository with idempotency keys, expected-base SHA, bounded retries, and conflict tests.
- Move each concern's generated outputs into a clearly owned state partition.
- Extract media first only after the writer protocol and artifact contract are verified.

## Validation

This change is limited to workflow credential scope and Git authentication. It does not move code, create repositories, migrate data, change schedules, or alter state contents. Workflow CI must pass before merge. A live push test is intentionally not performed from this PR.

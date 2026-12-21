# Private-state workflow credential and recovery runbook

**Applies to:** media production, weekly content drafts, and engineering knowledge workflows.

## Required repository configuration

Set the repository variable:

- `STATE_REPOSITORY`: the private state repository in `owner/name` form.

Set these secrets in the application repository:

### Artifact encryption
- Repository variable `STATE_ARTIFACT_AGE_RECIPIENT`: the public `age1...` recipient corresponding to the private identity below.
- Secret `STATE_ARTIFACT_AGE_IDENTITY`: the matching private age identity. Only persistence jobs use it. Generate and store the pair using the official age tool on a trusted machine; never commit the identity or include it in artifacts/logs. Keep a protected offline recovery copy and rotate the pair deliberately.

### `STATE_REPOSITORY_READ_TOKEN`
A fine-grained token scoped to the private state repository only, with **Contents: Read-only** permission. Use this token only in generation jobs to check out source events, evidence, approved content, and knowledge inputs.

### `STATE_REPOSITORY_WRITE_TOKEN`
A separate fine-grained token scoped to the private state repository only, with **Contents: Read and write** permission. Use this token only in persistence jobs that commit the generated media/content/knowledge artifacts.

Do not use a classic personal access token with broad account-wide scope when a repository-scoped fine-grained token is available. Apply an expiry and rotation policy. Never place token values in workflow YAML, repository files, artifacts, logs, or issue comments.

The workflows intentionally fail closed if `STATE_REPOSITORY_READ_TOKEN` is missing. They do not silently fall back to the write token.

## Job trust boundaries

| Job | State access | Credentials |
|---|---|---|
| Media generation | Read-only checkout; renders only content already approved for media generation | Read token plus narrowly scoped TTS/provider keys required by the renderer |
| Content generation | Read-only checkout; reads evidence and existing content approvals; creates drafts | Read token only |
| Knowledge generation | Read-only checkout; reads source events and evidence; builds snapshots | Read token only |
| Persistence jobs | Checkout and write only the intended state subdirectory/files | Write token |

Generation jobs must not receive the write token. Checkout credentials in generation jobs must use `persist-credentials: false`. Avoid adding arbitrary scripts, dependency installation, tests, or third-party actions to persistence jobs.

## Artifact and stale-state rules

- Artifacts are short-lived transfer objects, not the durable source of truth.
- Each generation job records the private-state commit SHA it read.
- The persistence job checks that its checkout is still at that exact SHA before applying generated outputs.
- If the state SHA differs, persistence fails closed. Do not bypass this check or force-push. Rerun generation from the latest state.
- Git rejects a non-fast-forward push if the branch advances after the checkout; do not force-push to resolve it.
- Content generation must seed its workspace from existing content records before generation so existing approval records are not accidentally dropped.
- Media rendering does not approve media. Written-content approval and media review remain separate records.

## Concurrency and future repository extraction

The current workflow-level `private-state-writes` concurrency group serializes these workflows within this repository. GitHub Actions concurrency is repository-scoped. A same-named group in a newly extracted repository is **not** a shared lock.

Before allowing any writer in another repository:
1. Keep all state writes routed through one state-owner workflow, or
2. Define disjoint state partitions and an optimistic concurrency/merge protocol with replay and conflict tests, or
3. Introduce a dedicated lock/queue only if measurements justify the additional operational dependency.

Do not create extracted repositories with direct private-state write tokens until this decision is implemented and tested.

## Writer inventory after this migration branch

The migration branch now isolates these private-state writes into generation and persistence jobs:

- `persistent-ingestion.yml`
- `engineering-analysis.yml`
- `engineering-knowledge.yml`
- `weekly-content-production.yml`
- `media-production.yml`
- `living-portfolio.yml`
- `human-approval.yml`
- `end-to-end-pipeline.yml` (manual integration snapshot only)

The following workflows are read-only consumers or public deployment workflows and should not receive a state write token:

- `dashboard-build.yml`
- `publish-approved-portfolio.yml`
- `daily-research-visibility.yml`
- `operational-health.yml`
- `cross-repository-quality.yml`
- `ecosystem-registry.yml`
- `production-readiness.yml`
- `research-os-tests.yml`

`private-state-smoke-test.yml` is a deliberate exception: it verifies read/write credentials on a temporary branch and must never write to `main`.

All generation jobs must use `STATE_REPOSITORY_READ_TOKEN` with `persist-credentials: false`. Only the corresponding persistence jobs receive `STATE_REPOSITORY_WRITE_TOKEN`. The approval workflow is special: the decision is initiated by a human through workflow dispatch, generated against an exact asset revision in a read-only workspace, then persisted only if the private-state base revision is unchanged.

### Important concurrency limitation

GitHub Actions concurrency groups are repository-scoped. The `private-state-writes` group serializes these workflows within this repository, but it is not a distributed lock across repositories or other automation systems. Before introducing another writer, move writes behind a single state-owner workflow/service or implement a tested cross-repository compare-and-swap/queue protocol. The current SHA check rejects stale snapshots; it does not provide a global lock.

## First-run validation checklist

- [ ] Confirm the read token can clone the private state repository but cannot push.
- [ ] Confirm the write token can push only to the private state repository.
- [ ] Confirm the three generation jobs fail closed when the read token is absent.
- [ ] Run a content workflow with existing approved and stale approval records; compare pre/post records.
- [ ] Run media generation with one approved and one unapproved content asset; confirm only the approved asset is selected.
- [ ] Run knowledge generation and compare all eight expected outputs against the previous implementation.
- [ ] Advance the private state branch during a controlled test; confirm persistence rejects the stale artifact.
- [ ] Confirm a persistence push conflict fails without force-push and can be recovered by rerunning generation.
- [ ] Confirm artifact retention is one day and artifacts contain only intended generated state files.
- [ ] Inspect GitHub Actions logs to confirm tokens are never printed.
- [ ] Run all repository CI, dependency, secret, and cross-repository quality gates.

## Rollback

If a new workflow fails, disable only that workflow or revert its workflow change. Keep the prior commit and previous workflow implementation available in Git history. Do not delete private state, approval records, or generated artifacts to recover. Re-run the previous workflow only after confirming that no duplicate generation or state write is in progress.

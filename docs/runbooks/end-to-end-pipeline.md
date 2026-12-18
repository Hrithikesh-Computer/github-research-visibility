# Phase 11 — End-to-end pipeline integration

## Stage order

The integrated runner executes the deterministic stages in order:

1. Analyze unprocessed source events into evidence and engineering changes.
2. Build knowledge projects, topics, links, decisions, patterns, questions, and milestones.
3. Build a review-only living portfolio snapshot.
4. Generate evidence-linked content drafts and approval projections.
5. Build the read-only dashboard.
6. Validate cross-stage evidence lineage and revision-bound approvals.

The runner does not generate media or publish/schedule external content. Media
remains a separate approval-gated stage.

## Fail-closed contracts

The integration validator rejects:
- Engineering changes or knowledge links that reference missing evidence.
- Content assets or claims that reference missing evidence.
- Content assets that reference unknown engineering changes.
- An approval marked approved for a different revision than the current asset.

Stale historical approvals may remain in the audit projection; they cannot
satisfy the current revision check.

## Workflow and persistence

The manual/scheduled workflow checks out trusted code from `main` and the
separate state branch, restores state, runs tests and the pipeline, then writes
state and generated review artifacts back to `ingestion-state`. A concurrency
group serializes writers.

The first operational run requires the Phase 10 state branch and GitHub Actions
Contents: write permission. It must be verified after the prerequisite PRs
are merged. This PR does not merge or deploy anything.


## Source refresh ordering

The integrated workflow now runs the repository event collector immediately
before the evidence-analysis pipeline. This removes reliance on a separately
scheduled ingestion run having completed first. The collector is idempotent:
it reuses persisted cursors and stable event IDs, so this refresh does not
duplicate already observed source events. Analysis remains bounded by the
`max_events` dispatch input (default 20) to respect GitHub API budgets; later
scheduled analysis runs continue draining the unprocessed backlog. The
workflow persists the refreshed event log and analysis outputs together in
the private state repository. Content remains draft-only and publication
continues to require exact-revision human approval.

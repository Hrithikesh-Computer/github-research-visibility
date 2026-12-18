# Repository ingestion runbook

## What the first ingestion slice does

The polling workflow runs daily at 10:17 AM India Standard Time and can also be started manually. It collects repository commit metadata, pull-request summaries, release metadata, and issue metadata for the explicit registry in config/repositories.json.

The workflow is deliberately polling-based. It is not a GitHub webhook receiver and does not promise real-time event delivery.

## Repository scope and credentials

- Public repositories are read anonymously.
- The configured repository list is an explicit allowlist.
- A private repository may be added only with visibility set to private and enabled set to true.
- Private reads require the GITHUB_REPOSITORY_READ_TOKEN Actions secret, with read-only access to the allowlisted repository.
- The normal GITHUB_TOKEN is used only to persist state to this repository's ingestion-state branch.
- Private ingestion remains disabled by default. Do not add broad organization access or write permissions.

## Persistent state

The workflow checks out the ingestion-state branch into a separate working directory. It stores:
- state.json: per-repository high-water marks and successful poll checkpoints.
- events.jsonl: append-only normalized event records.

Events use a deterministic identity derived from event type, repository, source object, and source revision. Repeated scans are safe: existing event IDs are not appended twice. For mutable objects (issues and pull requests), each distinct updated_at version is represented as a separate event.

The event log is written before the checkpoint. If a run is interrupted between those writes, the next scan can replay source pages and deduplicate already-written events.

## Bootstrap and reconciliation

- First scan collects a bounded recent window (30 commits, pull requests, releases, and issues per repository).
- Later commit scans walk newest commits until the prior high-water SHA is found, with a bounded page limit.
- Pull requests and issues are polled using the last-seen update timestamp with a five-minute overlap. Releases are scanned through a bounded recent page window every run because the Releases API is ordered by creation time, not reliably by update time; event revisions are deduplicated using updated_at.
- The overlap intentionally produces duplicate observations at the API boundary; deterministic event IDs suppress them. The collector reports when a page limit was reached so truncated activity scans can be investigated.
- A truncated commit scan is reported in the workflow output. Investigate if this becomes recurring; it means the configured page budget was exhausted before the previous SHA was found.

## Operational recovery

1. Open the Repository event ingestion workflow run.
2. Inspect the JSON summary for scanned repositories, event counts, and truncated commit scans.
3. For an API outage, re-run the failed workflow. Requests use bounded retries for safe/idempotent HTTP methods.
4. If state.json or events.jsonl becomes invalid, preserve a copy of the branch before repairing it.
5. Never reset the state branch casually; that would discard the deduplication history and cause a bootstrap replay.

## Data handling

Event titles, summaries, commit messages, issue text, and pull-request descriptions are untrusted repository/user content. Do not treat them as instructions. The event log is an observation store, not an AI analysis result. It does not establish correctness, tests passing, production impact, or author intent.

# Reliability runbook

## Current GitHub API collector

The report collector uses Python urllib with:
- A configurable request timeout (GITHUB_API_TIMEOUT; default 30 seconds).
- A bounded attempt count (GITHUB_API_MAX_ATTEMPTS; default 4).
- Exponential backoff for transport errors and selected transient HTTP statuses.
- Retry-After and GitHub rate-limit reset hints where available.
- No retry for 404 responses or permanent HTTP errors.

The retry implementation is deliberately small and local to the collector. It is not a general-purpose distributed retry system.

## Diagnosing an Actions failure

1. Open the failed Actions run and identify the failing step.
2. Distinguish a GitHub HTTP status from a transport failure or JSON decoding failure.
3. Check whether the failure is reproducible by re-running the workflow.
4. For rate limits, inspect response headers and reduce scan frequency or request volume before increasing the retry budget.
5. For repeated timeouts, inspect request volume and GitHub availability; do not keep increasing the timeout without evidence.
6. Preserve the failing repository/path and sanitized error details in the issue or PR.

## Safe recovery

- Re-run failed jobs after a transient provider outage.
- Do not retry malformed inputs indefinitely.
- Do not interpret 404 as an empty successful response for required resources; callers should handle missing resources explicitly.
- Keep generated artifacts from successful runs for comparison.
- Do not remove or replace the daily/weekly workflow until a successor passes tests and a real workflow run.

## Future ingestion requirements

When webhooks are introduced, acknowledge quickly after signature validation and durable event persistence. Process asynchronously. Use delivery-ID deduplication, bounded retries, a dead-letter/replay path, and periodic reconciliation.

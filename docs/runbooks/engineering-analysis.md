# Engineering evidence analysis runbook

## Purpose

This stage converts persisted GitHub source observations into evidence records and deterministic engineering-change records. It is not an AI reviewer and does not claim that a commit is correct, tests passed, or a system improved in production.

## Inputs and outputs

Input:
- \`data/ingestion/events.jsonl\` from the ingestion-state branch.
- The allowlisted repository registry in \`config/repositories.json\`.

Outputs:
- \`evidence.jsonl\`: source-linked GitHub observations with content hashes and verification status.
- \`engineering_changes.jsonl\`: commit/PR changes with a category, classification basis, observations, evidence links, and validation state.
- \`processed_events.jsonl\`: idempotency markers, written only after evidence and change outputs have been persisted.
- \`analysis_summary.json\`: per-run counts.

Events for issues and releases are preserved as evidence. A normalized engineering-change record is created only when a commit SHA is available (a commit event or PR head SHA). Pull-request records link separately to the PR URL and the exact head-commit URL.

## Evidence and interpretation boundary

- GitHub-returned commit titles, PR descriptions, paths, file statuses, stats, and available patches are marked \`observed\`.
- File metadata without a patch is retained as metadata evidence, not presented as a diff excerpt.
- Pull-request file collection is bounded to three 100-file pages; commit detail responses are treated conservatively at their API limit. If the bound is reached, `collection_limits.files_truncated=true` records that the file evidence may be incomplete.
- Classification is deterministic \`rule_based_v1\` triage based on the title and changed paths.
- The category and summary are marked as inferred.
- A test path may make \`tests_observed=yes\`; it never makes \`tests_executed=yes\` or \`tests_passed=yes\`.
- Tests, benchmarks, security review, author intent, and production outcomes remain \`unknown\` unless separate evidence is added.

## Idempotency and recovery

Stable event/evidence/change IDs make reprocessing safe. Each output JSONL file is atomically replaced after append. Processed-event markers are appended only after evidence and change records are durable. If a run stops between output writes, the next run can replay the event and suppress duplicates.

If JSONL parsing fails, stop and preserve the state branch before repair. Do not remove processed markers or reset the branch as a routine retry.

## Running locally

\`\`\`bash
python -m py_compile scripts/analyze_engineering_changes.py
python -m unittest discover -s tests -v
python scripts/analyze_engineering_changes.py --config config/repositories.json --state-dir data/ingestion
\`\`\`

The scheduled workflow runs at 11:00 AM IST after the 10:17 AM ingestion workflow. The state commit step stages the whole ingestion data directory so the first run succeeds even when there are no evidence/change JSONL files to add yet. It processes at most 20 unprocessed events per run to keep unauthenticated GitHub API traffic bounded. Configure the dedicated least-privilege GITHUB_REPOSITORY_READ_TOKEN secret before increasing this budget. It checks out application code from \`main\` and reads/writes the separate \`ingestion-state\` branch.

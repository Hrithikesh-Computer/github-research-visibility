# Research OS review decision ingestion

The browser Workbench exports a JSON review file. Import is a separate, explicit local operation; the browser does not send decisions to GitHub or a server.

## Import

Prepare three inputs:
- Workbench export: `research-os-review-decisions.json`
- Original `review-manifest.json` generated from the PDF snapshot
- Candidate array JSON from the benchmark candidate extraction step

Run from the repository root:

```bash
python research-os/engine/ingest_review_export.py \
  --export research-os-review-decisions.json \
  --manifest research-os/workspace/page-reviews/<source-id>/<pdf-sha>/review-manifest.json \
  --candidates research-os/workspace/candidates.json \
  --ledger research-os/workspace/review/decisions.jsonl
```

## Validation

Import checks schema version, source ID, PDF SHA-256, candidate identity, candidate source and page, decision status, reviewer identifier, and non-empty rationale. Repeating the same decision is idempotently skipped. A conflicting decision is blocked; no silent overwrite or amendment occurs.

The ledger is rewritten atomically and preserves existing entries. It is an append-only logical history, but local files do not provide distributed locking. Do not share one ledger across concurrent writers or multiple runners without a transactional database.

## Meaning of approval

An `approved` decision means the reviewer checked the extracted row against the rendered source page. It does not establish that the paper's claim is true, that the experiment is reproducible, or that all benchmark metadata is complete. It does not automatically create an accepted benchmark record.

To create a benchmark record, a separate workflow must capture and validate model, task, dataset, split, metric, value, direction, units, and evaluation protocol, then link the record to this reviewed decision and exact page locator.

## Amendments

Conflicting decisions are rejected. An amendment workflow must create a new event referencing the prior decision, with reviewer, rationale, timestamp, and explicit supersession. Editing old ledger entries is prohibited.

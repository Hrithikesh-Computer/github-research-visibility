# Benchmark evidence acceptance

Acceptance is a provenance and metadata gate. It does not prove a paper's claim, validate statistical significance, or reproduce an experiment.

## Required workflow

1. Extract a candidate from a source PDF.
2. Review its original rendered page in the Workbench.
3. Import the review export into the append-only decision ledger.
4. Manually complete every required benchmark field from the paper and its methods.
5. Link the record to the approved review decision and candidate.
6. Run the acceptance CLI. Only then is the record appended to the accepted metadata ledger.

## Example

```bash
python research-os/engine/accept_benchmark_record.py \
  --record completed-benchmark-record.json \
  --reviews research-os/workspace/review/decisions.jsonl \
  --accepted research-os/workspace/benchmarks/accepted.jsonl
```

The record must contain the canonical benchmark ID, source ID, exact page, task, model, dataset and split, metric and value, metric direction, evaluation protocol, review status, review decision ID, candidate ID, reviewer, review timestamp, and rationale. Unit, shot count, and contamination policy should be supplied where known; unknown conditions must not be guessed.

The acceptance engine requires an approved decision matching candidate, source, page, reviewer, and timestamp. It validates the complete normalized record, enforces canonical deterministic benchmark IDs, and rejects conflicting duplicates. Repeated identical acceptance is idempotent.

## Status semantics

- `acceptance_status=accepted_metadata_review`: required metadata and review provenance passed.
- `scientific_validation=not_established`: no independent reproduction or scientific verification is implied.
- `independently_reproduced=false`: remains false until a separate reproducibility workflow supplies evidence.

Accepted records are append-only JSONL. Local JSONL does not provide cross-process transactions or distributed locking; use a transactional database before concurrent multi-runner writes.

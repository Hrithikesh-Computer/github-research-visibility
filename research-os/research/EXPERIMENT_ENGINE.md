# Research OS experiment registry

The experiment engine records approved experiment specifications and externally generated run receipts. It does **not** execute arbitrary code, launch model jobs, download datasets, or claim scientific reproduction.

## Register a specification

Create a JSON spec containing:
- linked reviewed `benchmark_id`
- hypothesis and task
- exact model name/version
- dataset name/version/split
- metric, unit, direction and evaluation protocol
- immutable code revision
- complete JSON configuration
- random seed
- expected software/hardware environment

Register only after a human approves the plan:

```bash
python research-os/engine/register_experiment.py \
  --spec experiment-spec.json \
  --benchmark reviewed-benchmark.json \
  --reviewer your-handle \
  --approval-notes "Approved bounded reproduction attempt."
```

The engine validates the linked benchmark, requires its review status to be `reviewed`, creates a deterministic experiment ID, hashes the specification and records approval metadata.

## Record a completed run

A trusted, separately controlled executor must create a receipt with the experiment ID, spec checksum, code revision, completed status, finite numeric metrics, actual runtime environment, and SHA-256 hashes for output artifacts.

```bash
python research-os/engine/record_experiment_run.py \
  --receipt run-receipt.json
```

The registry verifies approval, exact spec hash, code revision, metrics and artifact hashes. It records a deterministic run ID and keeps `scientific_validation=not_established`.

## Safety and interpretation

- The registry never executes a command from a JSON spec.
- A receipt is supplied by an external executor; its claims are not independently attested by this module.
- A completed run is not automatically a successful reproduction. Reproduction requires a separately reviewed comparison of protocol, data, environment, statistical uncertainty and outcome.
- JSONL persistence uses atomic replacement for a single writer but does not provide cross-process locking or distributed transactions.
- Do not store secrets, credentials, personal data, or private dataset rows in specs or receipts.

# Benchmark comparability policy

Research OS records benchmark values as source-reported evidence, not as verified facts.

## Required provenance

Every record identifies its source, exact PDF page, task, model, dataset and split, metric, value, metric direction, and evaluation protocol. Capture shot count, metric unit, baseline, and contamination policy when reported.

## Comparison rule

Two records are comparable only when these dimensions match: task; dataset and split; metric and unit; metric direction; evaluation protocol; shot count; and data-contamination policy.

The model name is deliberately not a matching dimension: model comparison is often the purpose of the table. Model variants and inference settings must still be represented in model and protocol fields.

Missing metadata blocks comparison. Different metadata produces conditions_differ, not a winner/loser conclusion. Candidate or rejected records cannot support a comparison; both records must be reviewed.

## Interpretation safeguards

- A value copied from a paper remains source-reported evidence.
- Independently reproduced defaults to false and must never be inferred from citation presence.
- Higher-is-better versus lower-is-better must be explicit.
- Scores from different datasets, splits, metrics, units, or protocols must not be ranked together.
- A comparability decision does not establish statistical significance or causal superiority.
- Human review records reviewer identity, time, and rationale.

## Current limitation

The comparator validates metadata only. It does not parse tables automatically, verify that a cited page actually contains a value, estimate uncertainty, or reproduce experiments. Those require separate evidence checks.

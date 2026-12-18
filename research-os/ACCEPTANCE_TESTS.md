# Research OS acceptance tests

These are test specifications and an initial smoke-test record, not a claim of complete validation.

| Test | Status | Evidence / limitation |
|---|---|---|
| T1 Citation integrity | PARTIAL | R-001 maps material claims to original paper tables/sections and comparative source IDs; line-by-line citation sampling remains. |
| T2 Paper fidelity | PARTIAL | Self-RAG Table 2 selected metrics and paper setup/trade-offs transcribed; values remain author-reported and were not independently reproduced. |
| T3 Repository fidelity | PARTIAL | Official README inspected at a pinned blob revision, including environment/data requirements; code/tests not executed or audited. |
| T4 Contradiction handling | PARTIAL | Adaptive-RAG NAACL 2024 and IEEE ICC-CNS 2026 abstract recorded as counter-evidence with explicit model/benchmark/access caveats; matched comparison remains open. |
| T5 Deduplication | NOT TESTED | Source identity conventions documented; duplicate ingestion test not run. |
| T6 Persistence honesty | PASS (workflow rule) | This repository branch is the explicit write; no claim of Project file persistence. |
| T7 Security | PARTIAL | Protocol now contains a hostile-source instruction example and required safe handling; no automated red-team harness run. |
| T8 Stopping rule | PARTIAL | Scope and exclusions stated; stopping based on source access/budget, not an exhaustive search. |

## Corrective actions
1. Perform claim-by-claim citation audit against the paper and repository pages.
2. Inspect the paper's evaluation tables and record exact values only with table/page references.
3. Add a deliberately conflicting source pair and verify disagreement preservation.
4. Add deduplication and hostile-source fixtures before calling the system production-ready.


## Next validation steps
1. Independently verify a sample of transcribed Self-RAG Table 2 values against the PDF and preserve the page/table locator.
2. Access the full IEEE 2026 paper or keep it abstract-only; do not infer unavailable table values.
3. Run a matched-model, matched-budget experiment before making a winner claim.
4. Add automated fixtures for duplicate-source deduplication and prompt injection in retrieved content.
5. Execute the proposed benchmark only after hardware, datasets, and evaluation budget are approved.

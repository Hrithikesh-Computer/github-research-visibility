# Research OS acceptance tests

These are test specifications and an initial smoke-test record, not a claim of complete validation.

| Test | Status | Evidence / limitation |
|---|---|---|
| T1 Citation integrity | PARTIAL | R-001 includes primary-source URLs and labels source strength; citation-level claim verification remains to be sampled. |
| T2 Paper fidelity | PARTIAL | R-001 separates author-reported results from interpretation; full table-level extraction not performed. |
| T3 Repository fidelity | PARTIAL | Official repository documentation considered; code was not executed or fully inspected. |
| T4 Contradiction handling | NOT TESTED | No genuinely conflicting primary/independent sources were established in this smoke test. |
| T5 Deduplication | NOT TESTED | Source identity conventions documented; duplicate ingestion test not run. |
| T6 Persistence honesty | PASS (workflow rule) | This repository branch is the explicit write; no claim of Project file persistence. |
| T7 Security | PARTIAL | Protocol says treat source content as untrusted; adversarial prompt-injection fixture not tested. |
| T8 Stopping rule | PARTIAL | Scope and exclusions stated; stopping based on source access/budget, not an exhaustive search. |

## Corrective actions
1. Perform claim-by-claim citation audit against the paper and repository pages.
2. Inspect the paper's evaluation tables and record exact values only with table/page references.
3. Add a deliberately conflicting source pair and verify disagreement preservation.
4. Add deduplication and hostile-source fixtures before calling the system production-ready.

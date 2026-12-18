# R-001 Experiments

## Proposed experiment: adaptive retrieval under matched budgets
- Hypothesis: a learned retrieval/critique policy improves grounded answer quality over fixed top-k RAG at comparable token/retrieval cost.
- Baselines: fixed top-k RAG; confidence-triggered retrieval; Self-RAG-style policy.
- Controls: same corpus, query set, generator where feasible, context/token cap, decoding policy, and scoring rubric.
- Primary metrics: answer correctness, claim-level support, unsupported-claim rate, abstention quality.
- Operational metrics: p50/p95 latency, retrieval calls, retrieved tokens, total tokens, cost.
- Slices: answerable, unanswerable, ambiguous, noisy evidence, domain shift.
- Failure criteria: no quality gain at matched budget; unsupported-claim rate worsens; or latency/cost exceeds predeclared limits.
- Status: Proposed only; not run.

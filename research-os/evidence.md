# Claim–Evidence Matrix

| Claim ID | Claim | Supporting sources | Contradicting sources | Assessment |
|---|---|---|---|---|
| C-001 | Self-RAG uses learned reflection signals to decide when retrieval is needed and to critique retrieved/generation content. | S-001 | None inspected | Moderate — supported by the original paper; no independent replication assessed. |
| C-002 | The paper reports improvements over selected baselines on its evaluated knowledge-intensive tasks. | S-001 | No independent comparison inspected | Moderate — author-reported benchmark evidence, not a general guarantee. |
| C-003 | The official implementation has nontrivial setup/data requirements relevant to reproduction. | S-002 | None inspected | Moderate — documentation-level evidence; environment not executed. |
| C-004 | These sources establish production reliability and cost-effectiveness across arbitrary domains. | None | Not established | Unavailable — requires independent, workload-specific testing. |

## Unresolved questions
1. How does Self-RAG compare with current strong retrieval/reranking/generation baselines under a matched budget?
2. What are latency, token, and retrieval-cost trade-offs under realistic workloads?
3. How robust are reflection decisions under noisy retrieval, domain shift, and adversarial evidence?
4. What is the operational value relative to simpler adaptive retrieval policies?

# Claim–Evidence Matrix

| Claim ID | Claim | Supporting sources | Counter / qualifying evidence | Assessment |
|---|---|---|---|---|
| C-001 | Self-RAG learns reflection-token signals for retrieval decisions and critique of relevance, support, and response utility. | S-001, PDF Table 1 and method section; S-002 README | None required for method description | Strong for what the paper describes; not a validation of all runtime behaviour. |
| C-002 | Self-RAG reports strong results on its six evaluated task families. | S-001, Table 2 (PDF p.8) | S-003 reports weaker Self-RAG* aggregate EM/F1 than Adaptive-RAG in its own benchmark setup; model families/sizes differ. S-004's abstract says Self-RAG faithfulness is high but Adaptive-RAG has the stronger overall balance. | Moderate — author-reported results in each paper; comparisons are not all matched. |
| C-003 | Self-RAG has inference-time trade-offs between retrieval frequency, accuracy, citation support, and fluency. | S-001, Sec. 5.2 and Fig. 3 | The authors report retrieval reduction hurts PopQA more than PubHealth; higher support weighting improves citation precision but lowers MAUVE. | Strong for the reported within-paper trade-offs. |
| C-004 | Self-RAG is universally superior to Adaptive-RAG or simpler RAG in quality, latency, or cost. | None | S-003 and S-004 qualify this claim; S-004 reports a quality/latency trade-off. | Unsupported / unavailable — no universal ranking follows from the available evaluations. |
| C-005 | The official implementation's reproduction path has material environment and data requirements. | S-002 README | No independent environment run | Moderate — accurately reflects README statements; not a measured minimum. |
| C-006 | These sources establish production reliability, generalisation, and cost-effectiveness across arbitrary domains. | None | Paper benchmarks and abstract-level comparisons do not establish this. | Unavailable — requires matched, workload-specific, independently reproduced tests. |

## Apparent disagreement review
- S-001 reports that Self-RAG beats selected conventional and instruction-tuned retrieval baselines across its six-task evaluation.
- S-003 reports substantially higher aggregate EM/F1 for Adaptive-RAG than the included Self-RAG* row. Its footnote explicitly states that the Self-RAG model is LLaMA2 7B/13B while comparison columns use other model families/sizes. Treat this as a caveated cross-paper comparison, not a controlled refutation.
- S-004 reports a direct multi-generator HotpotQA comparison in its abstract: Adaptive-RAG has the strongest balance across quality/faithfulness metrics, while Self-RAG has higher faithfulness at increased latency. The full paper was not available, so this signal is provisional.
- Resolution: there is no justified universal winner. The studies differ in models, datasets, metrics, and access depth. A matched-budget, same-generator, same-corpus experiment remains necessary.

## Unresolved questions
1. How do Self-RAG and Adaptive-RAG compare with the same generator, corpus, retriever, query set, and cost budget?
2. What are p50/p95 latency, token cost, retrieval-call count, and evidence-grounded answer quality on production workloads?
3. How robust are reflection decisions under noisy retrieval, domain shift, conflicting evidence, and adversarial instructions in retrieved passages?
4. How much of the reported quality improvement depends on training data, critic signals, retrieval model, and decoding policy?
5. Can an adaptive policy preserve Self-RAG's faithfulness while reducing its latency overhead?

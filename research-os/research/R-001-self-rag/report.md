# R-001 — Self-RAG: paper, implementation, and comparative-evidence review

- Status: Bounded primary-source review; not a reproduction or systematic review.
- Date: 2026-12-18
- Modes: PAPER REVIEW + REPOSITORY REVIEW (README-level) + SYNTHESIS

## 1. Executive conclusion
Self-RAG is a learned adaptive-retrieval and self-critique framework. Its ICLR 2024 paper reports strong results against selected baselines on six task families. The paper also reports material trade-offs: retrieval frequency affects tasks differently, increasing the weight on evidence support can improve citation precision while reducing fluency, and the authors acknowledge that some generated claims can remain unsupported by citations.

The broader evidence does not justify calling Self-RAG a universal winner. Adaptive-RAG's NAACL 2024 paper reports stronger aggregate EM/F1 than its included Self-RAG* row, but explicitly compares different model families and sizes. A 2026 IEEE conference abstract describes a more direct multi-model HotpotQA comparison and reports an overall quality/efficiency balance in favour of Adaptive-RAG, while Self-RAG achieves higher faithfulness at greater latency. The 2026 source is abstract-only here, so its tables and methodology have not been independently checked.

**Conclusion:** Self-RAG is a serious candidate when evidence support and citation faithfulness matter. The choice against Adaptive-RAG or simpler RAG must be made under matched models, data, budgets, and workload metrics.

## 2. Scope and exclusions
Included:
- Original Self-RAG ICLR 2024 PDF, including method, experimental setup, main-results table, ablation/trade-off analysis, and ethical concerns.
- Authors' Self-RAG README at revision `8e4b13e6c64ca2cba48215eb718a01049e67725e`.
- Original Adaptive-RAG NAACL 2024 paper, including Table 1 and its comparison footnote.
- IEEE Xplore record/abstract for the 2026 Native RAG vs Self-RAG vs Adaptive-RAG comparison.

Excluded: executing Self-RAG or Adaptive-RAG code, downloading model weights or corpora, reproducing reported numbers, inspecting full source trees/tests for either method, accessing the full 2026 IEEE paper, systematic citation chasing, and production deployment.

## 3. Method and evidence selection
Primary sources were prioritised. Exact values below are transcribed only from the original paper table. Author-reported values are not independently reproduced. The 2024 Adaptive-RAG cross-model table is treated as a caveated comparison because its footnote explicitly identifies different base LMs/sizes. The 2026 IEEE result is marked abstract-only.

## 4. Findings
### 4.1 Self-RAG method
Self-RAG uses reflection tokens for four functions: `Retrieve` (whether to retrieve), `ISREL` (whether a passage is relevant), `ISSUP` (whether generated content is supported by the passage), and `ISUSE` (overall response utility). The model can skip retrieval, retrieve on demand, assess candidate passages, and use critique signals during segment-level generation selection. The paper's method and Table 1 define these reflection functions (ICLR paper, method section and Table 1).

### 4.2 Self-RAG reported evaluation
The paper evaluates six task families: PopQA and TriviaQA (short-form open-domain QA), PubHealth and ARC-Challenge (closed-set tasks), biography generation (FactScore), and ASQA long-form QA with citation/fluency metrics.

Selected Table 2 values (all author-reported):

| Metric | Self-RAG 7B | Self-RAG 13B |
|---|---:|---:|
| PopQA accuracy | 54.9 | 55.8 |
| TriviaQA accuracy | 66.4 | 69.3 |
| PubHealth accuracy | 72.4 | 74.5 |
| ARC-Challenge accuracy | 67.3 | 73.1 |
| Biography FactScore | 81.2 | 80.2 |
| ASQA exact match | 30.0 | 31.7 |
| ASQA ROUGE | 35.7 | 37.0 |
| ASQA MAUVE | 74.3 | 71.6 |
| ASQA citation precision | 66.9 | 70.3 |
| ASQA citation recall | 67.8 | 71.3 |

Source: Self-RAG ICLR paper, Table 2 (PDF p.8). Metrics are not interchangeable; notably, FactScore, accuracy, exact match, ROUGE, MAUVE, and citation precision/recall measure different outcomes.

### 4.3 Experimental setup and reproducibility notes
The paper reports 150k instruction-output training pairs; Llama 2 7B and 13B generator base models; a Llama 2 7B critic; Contriever-MS MARCO as the default retriever; up to ten retrieved documents per input during training description; and inference-time settings including retrieval threshold 0.2 for most tasks (0 for ALCE due to citation requirements), segment-level beam width 2, and greedy token decoding (Self-RAG ICLR paper, experimental settings section).

The authors' README gives more concrete environment examples:
- The demo corpus and embeddings are 9 GB total.
- Their demo retriever script was tested on one RTX 6000 (24 GB) and 100 GB RAM; they note it should be runnable with much smaller RAM.
- Their generator training setup used 8 A100 40 GB GPUs for 7B and 4 A100 80 GB GPUs for 13B.

These are author-documented examples/configurations, not proven minimum hardware requirements. The README also warns that 13B inference can run out of memory on a single 24 GB GPU. Code was not installed or executed in this review.

### 4.4 Limitations and internal trade-offs
The Self-RAG paper's Sec. 5.2 reports that:
- Increasing the `ISSUP` weight improves citation precision on ASQA but lowers MAUVE (fluency).
- Increasing the retrieval threshold reduces retrieval frequency; the resulting accuracy degradation is smaller on PubHealth and larger on PopQA.
- The authors state in their ethical-concerns section that some generated outputs can still contain claims not fully supported by citations.

This prevents interpreting reflection tokens as a guarantee of factual correctness or citation validity.

### 4.5 Comparative evidence and apparent disagreement
**Adaptive-RAG (NAACL 2024):** Its Table 1 reports Adaptive-RAG above the included Self-RAG* row in aggregate EM/F1 under the paper's evaluated collection. The critical footnote states Self-RAG* was trained with a different base LM (LLaMA2 7B/13B); comparison columns include FLAN-T5-XL (3B), FLAN-T5-XXL (11B), and GPT-3.5. Therefore, this is not a matched-model head-to-head comparison. It qualifies broad claims of universal Self-RAG superiority, but it does not settle which architecture wins under identical conditions.

**IEEE ICC-CNS 2026 abstract:** The abstract describes three RAG variants, LangChain/LangGraph orchestration, GPT-4o/Gemini 1.5 Pro/Claude 3 Sonnet generators, a FAISS dense retriever using `text-embedding-3-small`, and 1,000 HotpotQA distractor-setting validation questions. It reports Adaptive-RAG as the stronger overall balance across token F1, ROUGE-L, and RAGAS faithfulness, while Self-RAG achieves higher faithfulness at increased latency. The full paper, results tables, statistical analysis, and implementation were not accessible here. Treat this as a useful but provisional counter-signal, not a definitive ranking.

**Synthesis:** these findings are not logically inconsistent with the original Self-RAG paper. They use different benchmarks, model families, scoring metrics, and experimental setups. The correct conclusion is conditional performance, not universal dominance.

## 5. Claim–evidence matrix
See `../../evidence.md` for C-001 through C-006, including explicit counter-evidence and comparison caveats.

## 6. Practical implications
For production agentic systems:
- Consider Self-RAG when passage relevance, citation support, and selective retrieval are important.
- Benchmark against fixed top-k RAG, confidence-triggered retrieval, Adaptive-RAG, and retrieval-plus-reranking.
- Track unsupported-claim rate separately from answer correctness and citation precision.
- Measure retrieval calls, p50/p95 latency, tokens, and cost; do not use benchmark accuracy alone as the deployment criterion.
- Treat reflection scores as model predictions to validate, not as external proof that a claim is supported.

## 7. Proposed falsifiable experiment
**Hypothesis:** a learned reflection/critique policy improves grounded answer quality at a comparable cost/latency budget over simpler retrieval policies, while Adaptive-RAG may be more efficient on mixed-complexity workloads.

Design:
1. Freeze one corpus and a held-out query set spanning single-hop, multi-hop, unanswerable, noisy-evidence, and domain-shift queries.
2. Compare fixed top-k RAG, confidence-triggered retrieval, Adaptive-RAG, and Self-RAG.
3. Match generator, retriever, corpus, context budget, decoding settings, and evaluation sample wherever technically feasible. If model/architecture matching is impossible, report separate strata rather than pooling.
4. Score answer correctness, claim-level support, citation precision/recall, unsupported-claim rate, and abstention quality with blinded human adjudication on a subset.
5. Record p50/p95 latency, retrieval calls, retrieved tokens, total tokens, and cost.
6. Pre-register primary metrics, minimum meaningful effect, and acceptable cost/latency limits.

Failure criterion: Self-RAG does not improve claim support at matched budget, or its quality gain is outweighed by unacceptable latency/cost; Adaptive-RAG fails if its routing classifier misroutes complex queries often enough to lower answer correctness or evidence support.

Status: proposed only; not run.

## 8. Unresolved questions
1. Can Self-RAG and Adaptive-RAG be reproduced under a single matched generator/retriever/corpus setup?
2. How robust are reflection and complexity-classifier decisions under ambiguous or adversarially retrieved evidence?
3. What are the true operational costs using current inference systems and current model families?
4. Does increased citation precision persist on a domain-specific benchmark with expert adjudication?

## 9. Sources
- S-001: https://arxiv.org/abs/2310.11511 (ICLR 2024 paper; method, Table 2, Sec. 5.2, ethical concerns).
- S-002: https://github.com/AkariAsai/self-rag (README revision `8e4b13e6c64ca2cba48215eb718a01049e67725e`).
- S-003: https://aclanthology.org/2024.naacl-long.389/ (NAACL 2024; Table 1 and comparison footnote).
- S-004: https://doi.org/10.1109/ICC-CNS70518.2026.11606102 (IEEE ICC-CNS 2026 abstract only).

## 10. Knowledge-base update
Added S-003/S-004, expanded C-001–C-006, recorded reported metrics with provenance, and preserved the disagreement and non-comparability caveats. This remains a bounded review, not an independent reproduction or systematic review.

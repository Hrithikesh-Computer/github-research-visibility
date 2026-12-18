# R-001 — Self-RAG smoke-test review

- Status: Bounded source review; not a reproduction.
- Date: 2026-12-18
- Mode: PAPER REVIEW + REPOSITORY REVIEW (documentation-level)

## 1. Executive conclusion
Self-RAG is a research design in which a model learns reflection-token signals to decide whether retrieval is useful and to assess retrieved passages and generated output. The original paper reports gains over selected baselines on its evaluated tasks. The evidence reviewed here supports the method description and the existence of an implementation, but does not establish independent reproducibility, production reliability, or universal superiority over simpler RAG pipelines.

## 2. Scope
Included: original paper landing page/material and the authors' public implementation repository documentation. Excluded: running code, downloading model weights/corpora, reproducing benchmarks, independent replication, exhaustive literature search, and production evaluation.

## 3. Method
Prioritised the original paper and authors' repository. Claims are limited to first-party source descriptions. Repository documentation is setup evidence, not proof of runtime behaviour.

## 4. Findings
### Method
The paper introduces reflection-token signals for retrieval decisions and critique, including relevance of retrieved passages, support for generated statements, and usefulness of the response. The intended effect is adaptive retrieval and more controllable generation rather than retrieving indiscriminately for every query.

### Evaluation
The authors report evaluation on knowledge-intensive tasks and compare against selected baselines. These results apply to the paper's experimental setup. They do not establish gains for every corpus, domain, model size, latency budget, or production workload.

### Implementation
The official repository provides implementation material and setup guidance. Reproduction requires attention to checkpoint availability, retrieval data/index configuration, dependencies, and compute. No installation or execution was performed for this review.

## 5. Competing approaches
Compare fixed top-k retrieve-then-generate RAG, confidence-triggered retrieval, retrieval plus reranking, and learned reflection/critique. Hold corpus, generator, context budget, retrieval budget, and evaluation set constant where possible.

## 6. Claim–evidence matrix
See ../../evidence.md. Assessments are moderate where supported by first-party sources and unavailable where independent evidence is absent.

## 7. Limitations and uncertainty
- Evidence is dominated by the original authors' paper and implementation.
- No independent replication was inspected.
- Exact benchmark numbers were not copied; consult the paper's tables before quoting them.
- No cost/latency measurement was conducted.
- No tests for noisy retrieval, domain shift, prompt injection in retrieved passages, or long-tail queries were run.

## 8. Practical implications
For production agentic systems, treat Self-RAG as a candidate control strategy, not a drop-in reliability guarantee. Compare it against a simpler adaptive retrieval baseline. Instrument retrieval decisions, passage relevance, answer support, latency, token use, and abstention/correction behaviour.

## 9. Proposed falsifiable experiment
Hypothesis: learned retrieval/critique decisions improve grounded answer quality at comparable retrieval and token budgets over fixed top-k RAG.

1. Freeze one representative corpus and held-out query set.
2. Compare fixed top-k, confidence-triggered retrieval, and Self-RAG-style policy.
3. Keep generator and maximum context budget matched.
4. Blindly score answer correctness, citation support, abstention quality, and unsupported-claim rate.
5. Record p50/p95 latency, retrieved tokens, total tokens, retrieval calls, and cost.
6. Stratify answerable/unanswerable, ambiguous, noisy-retrieval, and domain-shift cases.

Failure criterion: no meaningful quality improvement at matched budget, or gains are offset by unacceptable latency/cost or worse unsupported-claim rate.

## 10. Unresolved questions
See ../../evidence.md. Priority: matched-budget comparison with current baselines and independent evaluation.

## 11. Sources
- S-001: https://arxiv.org/abs/2310.11511
- S-002: https://github.com/AkariAsai/self-rag

## 12. Knowledge-base update
Added S-001/S-002 and C-001 through C-004. This is a first-pass source review, not a systematic review.

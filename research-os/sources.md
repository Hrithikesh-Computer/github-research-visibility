# Source Register

| Source ID | Title | Type | Author | Published | URL |
|---|---|---|---|---|---|
| S-001 | Self-RAG: Learning to Retrieve, Generate, and Critique through Self-Reflection | Original paper | Akari Asai, Zeqiu Wu, Yizhong Wang, Avirup Sil, Hannaneh Hajishirzi | arXiv 2023; ICLR 2024 | https://arxiv.org/abs/2310.11511 · https://proceedings.iclr.cc/paper_files/paper/2024/hash/25f7be9694d7b32d5cc670927b8091e1-Paper-Conference.pdf |
| S-002 | Self-RAG official implementation | Original repository | AkariAsai et al. | Accessed 2026-12-18; README revision `8e4b13e6c64ca2cba48215eb718a01049e67725e` | https://github.com/AkariAsai/self-rag |
| S-003 | Adaptive-RAG: Learning to Adapt Retrieval-Augmented Large Language Models through Question Complexity | NAACL 2024 paper | Soyeong Jeong, Jinheon Baek, Sukmin Cho, Sung Ju Hwang, Jong C. Park | NAACL 2024 | https://aclanthology.org/2024.naacl-long.389/ · https://doi.org/10.18653/v1/2024.naacl-long.389 |
| S-004 | Design and Evaluation of Agentic RAG Systems: Native, Self-RAG, and Adaptive RAG | IEEE conference paper abstract | Yuvaraju Chinnam, Saikiran Gogineni, G. Suryanarayana, Vineeth Botsa, Nithin Babu Kuduthuru, Anjusha N. Pimpalshende | ICC-CNS 2026; conference 11–13 June 2026; added to IEEE Xplore 21 July 2026 | https://doi.org/10.1109/ICC-CNS70518.2026.11606102 |

## Source assessment
### S-001 — Self-RAG
- Original ICLR 2024 conference paper PDF inspected, including method, experimental settings, Table 2, ablations, retrieval-threshold analysis, and ethical concerns.
- The paper reports six task families: PopQA, TriviaQA, PubHealth, ARC-Challenge, biography generation, and ASQA long-form QA/citations.
- Selected Table 2 values are transcribed into R-001 with metric labels; these remain author-reported results, not independent reproduction.
- The paper explicitly describes a citation-support/fluency trade-off and says outputs may still contain claims not fully supported by citations.
- Access limitations: no external replication or current-model re-run.

### S-002 — Self-RAG implementation
- Official README inspected at the revision listed above; source code/tests were not inspected in this smoke test.
- README reports a 9 GB demo corpus plus embeddings; a demo retriever was tested by the authors using one RTX 6000 (24 GB) and 100 GB RAM.
- README reports training setups of 8 A100 40 GB GPUs for 7B and 4 A100 80 GB GPUs for 13B. These are reported author configurations, not proven minimum requirements.
- Code was not installed or executed.

### S-003 — Adaptive-RAG
- Original NAACL 2024 paper and Table 1 inspected.
- The paper proposes selecting no-retrieval, single-step, or multi-step retrieval by query-complexity classification.
- Its Table 1 reports Adaptive-RAG above the included Self-RAG* row on aggregate EM/F1 for the paper's evaluated setup. However, the table footnote says Self-RAG* uses LLaMA2 (7B/13B), while the other columns use FLAN-T5-XL (3B), FLAN-T5-XXL (11B), or GPT-3.5. This is not a model-matched head-to-head comparison.
- The result is useful counter-evidence against universal superiority claims, not a definitive ranking under controlled identical models.

### S-004 — 2026 direct multi-model comparison
- IEEE Xplore record and abstract inspected; full paper text/results tables were not accessible in this review.
- Abstract describes Native RAG, Self-RAG, and Adaptive-RAG implemented with LangChain/LangGraph, generators GPT-4o, Gemini 1.5 Pro, Claude 3 Sonnet, FAISS dense retrieval and text-embedding-3-small; evaluation on 1,000 HotpotQA distractor-setting validation questions.
- Abstract reports Adaptive-RAG as the strongest overall balance across token F1, ROUGE-L and RAGAS faithfulness, while Self-RAG gives higher faithfulness at increased latency.
- This is a direct comparative signal, but abstract-only access means implementation details, precise numbers, statistical uncertainty, and full limitations remain unverified.

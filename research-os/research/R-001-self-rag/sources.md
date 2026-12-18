# R-001 Source Notes

## S-001 — Self-RAG paper
- URL: https://arxiv.org/abs/2310.11511
- Official ICLR PDF: https://proceedings.iclr.cc/paper_files/paper/2024/hash/25f7be9694d7b32d5cc670927b8091e1-Paper-Conference.pdf
- Type: Original research paper; ICLR 2024
- Authors: Akari Asai, Zeqiu Wu, Yizhong Wang, Avirup Sil, Hannaneh Hajishirzi
- Inspected: method/reflection token definitions, experimental setup, Table 2, ablations, threshold analysis, ethical concerns.
- Findings: author-reported six-task benchmark results; internal citation-support/fluency and retrieval-frequency/accuracy trade-offs.
- Limitations: no independent reproduction; no current model re-run; paper's reported results are tied to its experimental settings.

## S-002 — Official Self-RAG repository
- URL: https://github.com/AkariAsai/self-rag
- README blob at accessed revision: `8e4b13e6c64ca2cba48215eb718a01049e67725e`
- Inspected: installation, quick start, demo corpus, retriever setup, training and inference sections of README.
- Key documentation: 9 GB demo corpus+embeddings; authors' demo environment tested on one RTX 6000 (24 GB) and 100 GB RAM; training examples use 8 A100 40 GB for 7B and 4 A100 80 GB for 13B.
- Limitations: no code execution, no dependency install, no checkpoint download, no repository tests/source audit. Documented environment is not asserted as minimum hardware.

## S-003 — Adaptive-RAG
- URL: https://aclanthology.org/2024.naacl-long.389/
- DOI: https://doi.org/10.18653/v1/2024.naacl-long.389
- Type: NAACL 2024 original paper
- Authors: Soyeong Jeong, Jinheon Baek, Sukmin Cho, Sung Ju Hwang, Jong C. Park
- Inspected: method, Table 1, comparison footnote, limitations.
- Key caveat: Table 1 explicitly notes Self-RAG* uses a different base LM (LLaMA2 7B/13B) from the FLAN-T5/GPT-3.5 columns. Avoid describing this as a matched-model result.

## S-004 — 2026 direct multi-model comparison
- URL: https://doi.org/10.1109/ICC-CNS70518.2026.11606102
- Type: IEEE conference publication; ICC-CNS 2026
- Authors: Yuvaraju Chinnam, Saikiran Gogineni, G. Suryanarayana, Vineeth Botsa, Nithin Babu Kuduthuru, Anjusha N. Pimpalshende
- Access: IEEE Xplore record and abstract only, accessed 2026-12-18; conference date 11–13 June 2026; Xplore added 21 July 2026.
- Abstract describes 1,000 HotpotQA distractor-setting validation questions, three generator models and a unified LangChain/LangGraph framework. It reports a quality/latency trade-off between Adaptive-RAG and Self-RAG.
- Limitation: full paper/tables/code not inspected; no numerical score or statistical claim is copied into R-001.

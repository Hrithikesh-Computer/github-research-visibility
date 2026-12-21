# Repository ownership and concern-separation matrix

**Snapshot:** 2026-12-21  
**Purpose:** Give each repository one clear responsibility, prevent the platform repository from becoming a catch-all, and make the public/private boundary explicit.

This matrix is an initial ownership classification based on repository metadata and current README/tree inspection. It is not a full source-code or deployment audit. Revisit each row when implementation details change.

## Portfolio and platform repositories

| Repository | Visibility | Primary responsibility | Keep / change |
|---|---|---|---|
| `Hrithikesh-Computer` | Public | Public profile and entry point for the four engineering pillars | Keep presentation and curated links only. Do not duplicate operational dashboards or implementation code here. |
| `github-research-visibility` | Public | Public GitHub source ingestion, normalization, evidence provenance, public registry, and thin orchestration | Keep as the core platform. Extract content, media, and knowledge concerns in staged migrations. |
| `github-research-visibility-state` | Private | Durable events, checkpoints, evidence records, private drafts, approvals, media, and operational history | Keep private. Treat as data/state boundary, not an application-code dumping ground. |
| `research-intelligence` | Private | Independent research discovery and analysis across academic/public sources, backtesting, and research dashboards | Keep separate from GitHub engineering activity intelligence. Clarify its own product boundary, source coverage, evaluation, and retention policy. |
| `production-agentic-ai` | Public | Agent authority, orchestration, context/memory, reliability lessons, and bounded reference implementations | Keep as the agentic-systems engineering reference. Avoid adding unrelated GitHub ingestion or portfolio automation. |
| `llm-api-resilience` | Public | Provider-neutral LLM API contracts, capability profiles, transport, and resilience tests | Keep as a focused provider-abstraction library/PoC. Do not absorb agent orchestration or research discovery. |
| `my-portfolio-website` | Private | React/Firebase website presentation and curated portfolio content | Keep as UI/presentation. Consume the public registry read-only; do not run research processing here. |
| `my-portfolio-website-backend` | Private | Firebase contact endpoint, validation, rate limiting, email delivery | Keep as a narrowly scoped backend. No portfolio rendering or research jobs. |

## Independent project and learning repositories

| Repository | Visibility | Primary responsibility | Keep / change |
|---|---|---|---|
| `Client_Side_Interview_Assistant` | Private | Experimental browser interview UI and ONNX/Web Speech prototype | Keep isolated as a prototype. Do not merge into agentic core until model quality, decoder behavior, and browser compatibility are validated. |
| `RAG_Sanskrit_Ritikesh_Nimje` | Private | Experimental Sanskrit-document RAG notebook | Keep as an isolated research prototype. First add a reproducible corpus, Sanskrit retrieval evaluation, answer-faithfulness checks, and pinned environment before productization. |
| `fall_incident_analyser` | Private | Browser-based fall-screening experiment using pose heuristics and optional Gemini review | Keep isolated and explicitly non-clinical. Do not combine with interview assistant or production agent platform. No medical/emergency claims. |
| `research-prerequisites` | Public | Research methodology, reproducibility, evidence appraisal, and claim discipline guide | Keep as a reusable research foundation. It supports research intelligence but is not a runtime dependency. |
| `hard-problems-polya` | Public | Broad algorithm problem-solving practice and Pólya workflow | Keep as the broad learning/research index. Link to focused deep studies rather than duplicate them. |
| `median-two-sorted-arrays-polya` | Public | Focused median/order-statistic contract study and differential tests | Keep as the authoritative focused study; maintain a one-way explanatory link from the broader Pólya repository. |

## Non-goals and boundaries

- Do not merge all private projects into the public engineering platform.
- Do not make private repositories public to simplify portfolio discovery.
- Do not treat the public project registry as an operational dependency or a proof of production health.
- Do not split every folder into a repository. Extract only where ownership, lifecycle, dependencies, permissions, or release cadence are independently meaningful.
- Do not introduce microservices, a broker, or a new database merely because repositories are separated.
- Do not create a new repository for every small prototype; keep standalone experiments isolated until they have a stable interface and sustained maintenance need.

## Cross-repository concern boundaries

### 1. Engineering intelligence versus research intelligence
- `github-research-visibility` answers: what changed in the user's public engineering repositories, what source evidence supports it, and what portfolio/content drafts can be reviewed?
- `research-intelligence` answers: what is happening in selected research domains across scholarly and public discussion sources, what evidence supports a trend, and how does a method perform retrospectively?
- They may share generic schemas or evaluation practices later, but must not share source-specific assumptions or conflate GitHub activity with research novelty.

### 2. Agent systems versus provider infrastructure
- `production-agentic-ai` owns authority, state transitions, approval semantics, orchestration, recovery, and agent-level evaluation.
- `llm-api-resilience` owns provider request/response contracts, capability negotiation, transport, and normalized provider failures.
- The agent repository may depend on a released provider abstraction, but provider code must not absorb agent policy.

### 3. Portfolio presentation versus portfolio evidence
- `github-research-visibility` owns the curated public project registry and source-linked evidence references.
- `my-portfolio-website` owns visual presentation and user experience.
- `Hrithikesh-Computer` owns the public profile entry point.
- The private backend owns contact submission handling only.
- No presentation layer should independently infer test status, deployment status, or impact.

### 4. Prototypes versus validated systems
- Browser interview, Sanskrit RAG, and fall-screening projects remain independent prototypes.
- Their limitations belong in their own READMEs and portfolio descriptions.
- Promotion requires reproducible tests, representative evaluation datasets, safety review where relevant, operational ownership, and a documented claim boundary.

## Initial structural audit flags

These are findings to investigate before moving files; they are not instructions to delete anything.

1. `github-research-visibility` contains both `research-os/` and `research_os/`. The latter currently contains only `__init__.py` in the observed tree. Confirm import/package intent and test discovery before retaining or removing either path.
2. The same repository contains both `config/repositories.json` and `config/repositories.yaml`. Determine which file each workflow and script reads; designate one canonical ingestion allowlist and make the other a generated/compatibility artifact or remove it after reference analysis.
3. `scripts/` currently includes ingestion, evidence analysis, knowledge, portfolio, content, media, PDF reporting, operations, and publication builders. This is the concrete catch-all boundary to reduce in the staged plan.
4. `tests/` spans all these concerns. During extraction, tests should move with the behavior they own, while contract/acceptance tests remain at integration boundaries.
5. The workflow directory has separate schedules for many concerns plus an end-to-end orchestrator. Preserve schedules and state semantics during migration; avoid duplicate runs while old and new workflows coexist.

## Recommended execution order

1. Stabilize the core and record the baseline; resolve the currently observed failing `production-agentic-ai` Ruff CI separately from this platform decomposition.
2. Extract media production first because it has distinct TTS/FFmpeg dependencies, provider quotas, manual trigger, artifacts, and review lifecycle.
3. Extract content generation and exact-revision approval as one bounded domain; keep publication credentials outside it.
4. Extract knowledge mapping and snapshot generation.
5. Decide whether static publication merits its own repository; keep PDF reports independent but in the core until a separate lifecycle is demonstrated.
6. Keep all private project prototypes isolated and improve each on its own evidence and validation path.
7. Update registry/profile/portfolio references only after new repositories are reviewed, public visibility is intentionally chosen, and quality gates pass.

## Definition of done for any extraction

- One named owner and one bounded responsibility.
- Versioned input/output contracts and compatibility fixtures.
- Independent clean-clone setup, tests, CI, dependency/security checks, and runbook.
- Least-privilege credentials and an explicit data classification.
- Deterministic migration with backup and restore evidence.
- At least three successful parity executions before the old workflow is retired.
- Documented rollback and no loss of approvals, provenance, or historical state.
- Registry and portfolio claims updated to match verified evidence.

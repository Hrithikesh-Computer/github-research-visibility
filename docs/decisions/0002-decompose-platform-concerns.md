# ADR-0002: Decompose the engineering-intelligence platform by bounded responsibility

- **Status:** Proposed
- **Date:** 2026-12-21
- **Decision owners:** Repository maintainer
- **Scope:** `github-research-visibility` and its private state repository

## Context

The platform currently combines public-source ingestion, event normalization, evidence analysis, engineering knowledge mapping, portfolio generation, written-content generation, human approval, media production, dashboards, operational health, backups, and publication workflows.

The existing public/private split is valuable and must remain. The public application repository contains code and reviewed public configuration; the private state repository contains operational events, checkpoints, evidence ledgers, approvals, generated drafts, and media artifacts. Public consumers read only reviewed registry or publication outputs.

The concern is not that the current system is inherently incorrect. It is that independent lifecycle, runtime, dependency, permission, and failure domains are coupled in one application repository. This increases CI blast radius, makes ownership unclear, and encourages unrelated workflows to share release cadence.

## Decision

Move toward a modular, multi-repository architecture organized around bounded contexts. Do not perform a big-bang extraction. First define contracts, ownership, and migration gates; then extract one independently deployable concern at a time.

### Target repository boundaries

| Proposed repository | Owns | Explicitly does not own |
|---|---|---|
| `github-research-visibility` (retain as core) | Public-source allowlist; GitHub ingestion; event normalization; source provenance; evidence extraction; stable event/evidence contracts; cross-repo orchestration | Article authoring, TTS/FFmpeg, portfolio UI, private operational state |
| `engineering-knowledge` | Mapping evidence to projects/topics; trend/pattern candidates; decision candidates; open questions; knowledge snapshots and their evaluation | GitHub polling, content rendering, publication |
| `engineering-content-studio` | Evidence-linked content drafts; author context; revision hashing; claim/evidence ledger; human review and exact-revision approval records | Source ingestion, media rendering, deployment |
| `engineering-media-pipeline` | Approved-revision media rendering; TTS/FFmpeg adapters; media provenance; media-specific review; bounded artifact production | Written-content approval, article publication, ingestion |
| `portfolio-publisher` (optional; extract only if it has an independent release lifecycle) | Build public static profile/articles from approved inputs; deployment guard; publication manifest | Draft generation, approval decisions, ingestion |
| `github-research-visibility-state` (retain private) | Durable operational state, source events/checkpoints, evidence records, private drafts, approval ledgers, generated artifacts, backup metadata | Executable application code and public project registry |
| Existing portfolio frontend/backend | Website presentation and contact service respectively | Research ingestion, content authoring, media generation |

The existing daily PDF/report workflow should remain an independently scheduled workflow initially. Extract it only if it gains its own users, dependency set, release cadence, or operational SLO.

### Ownership rules

1. Each extracted repository owns its code, tests, configuration schema, CI, release process, and runbooks.
2. Cross-repository communication uses versioned, documented contracts—not imports from another repository's source tree.
3. The private state repository remains the only durable store for private operational records until a separately reviewed storage migration is approved.
4. Public repositories may contain only public source references and approved claim-level evidence. Never export raw private events, private metadata, tokens, or internal paths.
5. The public project registry remains curated metadata, not an ingestion allowlist and not proof of runtime health.
6. Approval is bound to an immutable asset ID plus content revision/hash. Any content mutation invalidates prior approval.
7. Media generation consumes only an exact approved written revision. Media approval is a separate decision.
8. Publication consumes only eligible approved inputs and requires explicit operator confirmation. No generator can approve or publish its own output.
9. Each service must fail closed when required provenance, schema, approval, or visibility checks are missing.
10. Do not introduce a message broker or distributed runtime solely to justify repository separation. Start with scheduled workflows and immutable/versioned artifacts where adequate.

## Contract boundaries

Define versioned JSON schemas and compatibility tests for:

- `SourceEvent`: source repository, event type, stable source ID, canonical URL, observed timestamp, source revision, and normalized payload.
- `EvidenceRecord`: source-event reference, source URL/revision, extraction method/version, claim/evidence type, and verification state.
- `EngineeringChange`: deterministic ID, evidence references, classification, and explicit uncertainty.
- `KnowledgeSnapshot`: input watermark, mapping/config version, generated-at timestamp, and reproducibility metadata.
- `ContentAsset`: asset ID, revision/hash, source evidence IDs, author context version, and draft status.
- `ApprovalRecord`: actor, action, exact asset revision/hash, timestamp, and decision rationale.
- `MediaAsset`: source approved content revision, media recipe/version, provider/model metadata, artifact checksum, and media review status.
- `PublicationManifest`: exact registry, profile, article and asset revisions authorized for publication.

Contracts must reject unknown required enum values, missing provenance, stale approvals, and unsupported schema versions. Add backward/forward compatibility fixtures before moving producers or consumers.

## Migration sequence

### Phase 0 — inventory and freeze boundaries
- Produce a file/workflow/dependency/secret/state ownership inventory.
- Identify duplicate implementations, unused code, and workflows that share state.
- Record current baseline tests, workflow status, artifact formats, and schedules.
- No code moves and no state mutation.

### Phase 1 — isolate media production
- Extract the manual TTS/FFmpeg workflow and renderer into `engineering-media-pipeline`.
- Input: approved content asset ID, immutable revision/hash, and read-only access to its evidence manifest.
- Output: private media artifact plus provenance and a separate media-review record.
- Prove that missing, stale, or revoked approval blocks rendering.
- Keep the current workflow as a compatibility wrapper until parity is demonstrated.

### Phase 2 — isolate written content and approval
- Extract deterministic content transformations, author-context templates, revisioning, claim/evidence ledger, and approval state machine into `engineering-content-studio`.
- Preserve exact-revision approvals and actor attribution.
- Ensure no publishing credential is available to the content generator.

### Phase 3 — isolate knowledge processing
- Extract evidence-to-project/topic mapping, trend analysis, decision candidates, and knowledge snapshots into `engineering-knowledge`.
- Require input watermarks and deterministic rebuilds.
- Keep source ingestion and provenance canonical in the core.

### Phase 4 — optional publisher extraction
- Extract static-site building/deployment only if operational independence justifies it.
- Preserve manual typed confirmation and deploy only an immutable publication manifest.
- The Firebase portfolio remains an independent consumer of the curated public registry.

### Phase 5 — reduce core to source/evidence platform
- Remove extracted implementation only after consumers use versioned contracts and compatibility tests pass.
- Keep orchestration thin; avoid a new monolith across repositories.
- Update public registry, profile, docs, and portfolio links only after each extracted repository is public and reviewed.

## Required migration gates

A phase is not complete until all applicable gates pass:

- Clean-clone setup and deterministic tests pass.
- CI is green on supported Python versions.
- Dependency and secret scans pass.
- Contract compatibility tests pass against the previous and new implementation.
- No public/private boundary regression is detected.
- A dry-run migration can be repeated without duplicate or lost records.
- Existing state is backed up and restore-tested before any schema or path migration.
- The old workflow remains available for rollback until the new workflow has completed at least three successful scheduled/manual runs.
- Runbooks document ownership, credentials, rollback, recovery, and failure handling.
- Registry and portfolio links are updated only after public readiness.

## Consequences

### Positive
- Smaller CI and deployment blast radius.
- Clearer security and credential boundaries.
- Independent release cadence and testing.
- More understandable ownership and operational responsibilities.
- Easier replacement of media, content, or knowledge implementations.

### Costs and risks
- More repositories, workflows, permissions, and dependency maintenance.
- Contract versioning and compatibility work.
- Cross-repository observability and release coordination become necessary.
- Premature extraction can create distributed monoliths and duplicated state.

## Non-goals

- Rewriting the platform in microservices.
- Introducing a broker, database, or cloud storage provider without a measured need.
- Making private state public.
- Automatically publishing generated content.
- Claiming production readiness merely because the repository split is complete.

## Rollback

For each phase, keep the previous workflow and data format readable until the new path has passed the migration gates. Switch orchestration back to the previous workflow if contract checks, state reconciliation, approval verification, or artifact validation fail. Never roll back by deleting private state or overwriting an approval ledger.

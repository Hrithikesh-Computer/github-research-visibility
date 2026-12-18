# Engineering Intelligence Platform — roadmap

## Product objective

Turn the user's own GitHub engineering work into a durable, evidence-linked record of projects, decisions, experiments, research progress, and portfolio outcomes. Generate written and audiovisual material from that record while keeping the user in control of every approval and external publication.

The first deployment is personal-only. The architecture may leave room for a future multi-user product, but SaaS features are not part of the initial build.

## Locked operating principles

1. **Evidence before content.** Every material technical claim must link to source evidence or be explicitly labelled author-confirmed, inferred, or unknown.
2. **One source of truth.** Repository observations, normalized engineering changes, evidence, portfolio records, and content assets share stable IDs and provenance.
3. **Human authority.** AI may analyze and draft. It cannot approve its own work, merge code, publish, schedule, or send content.

## Current baseline

The current pipeline:
- Discovers non-archived, non-fork public repositories for one GitHub owner.
- Reads metadata, languages, README context, up to eight recent commits, changed paths, aggregate diff stats, and available text patches.
- Ranks candidate commits with a heuristic score from 0 to 8.
- Produces a master PDF plus five platform-specific PDF drafts.
- Creates or updates a GitHub review issue and uploads an Actions artifact.
- Does not execute repository code, run tests, benchmark systems, audit security, scan private repositories, or publish externally.

The existing report scripts and workflows stay in place until replacements demonstrate parity.

## Phases

### Phase 0 — reliability and architecture foundation
- Pin current runtime dependencies.
- Add bounded retry/backoff for transient GitHub API and network failures.
- Add CI for syntax and unit tests.
- Correct documentation to describe the eight-commit collector accurately.
- Add architecture, safety, and reliability documentation.
- Define versioned engineering-change, evidence, and approval schemas.
- Store profile, repository scope, and safety configuration separately from code.

**Exit criteria:** CI passes, retry behaviour is unit-tested, schemas parse, report generation retains its current purpose, and scheduled/manual workflows are preserved.

### Phase 1 — repository ingestion
- [x] Add an explicit repository registry for the personal public-repository scope.
- [x] Poll commits, pull requests, releases, and issues on a scheduled/manual workflow.
- [x] Normalize records with stable IDs and source URLs.
- [x] Persist an append-only event log and per-repository checkpoints on a separate branch.
- [x] Deduplicate repeated observations and mutable issue/PR revisions.
- [x] Resume commit backlog scans from a pinned target SHA and page cursor.
- [x] Keep private repositories disabled unless explicitly allowlisted and a separate read token is configured.
- [ ] Replace polling with signed GitHub webhooks once a durable receiver is deployed.
- [ ] Add an explicit dead-letter/replay surface and monitor missed-event reconciliation.

### Phase 2 — evidence and engineering-change engine
- [x] Normalize commit and pull-request observations into engineering-change records.
- [x] Preserve source event, commit, file and patch provenance with stable evidence IDs and content hashes.
- [x] Separate observed facts from rule-based inferred classification.
- [x] Distinguish test files observed from tests executed and tests verified as passing.
- [x] Add deterministic routing for architecture, reliability, performance, correctness, data, security, developer experience and documentation.
- [x] Validate input events and generated evidence/change records against versioned JSON Schemas.
- [x] Make evidence/change persistence idempotent and atomic; process bounded event batches.
- [x] Expose explicit collection limits when a source response reaches the configured/API file bound.
- [ ] Add test-run, benchmark and security-review evidence adapters.
- [ ] Add author-confirmation records and review transitions.
- [ ] Add cross-run schema migration and historical-record validation tooling.

### Phase 3 — engineering intelligence and knowledge
- [x] Add curated project records for each configured public repository.
- [x] Add a controlled research-topic vocabulary and explainable phrase matching.
- [x] Link engineering changes to source evidence and project/topic records.
- [x] Generate cross-repository recurrence candidates only when at least two changes across at least two repositories match a topic.
- [x] Generate architectural decision candidates that explicitly require author confirmation.
- [x] Aggregate repeated open questions and preserve their change/evidence lineage.
- [x] Build an observed milestone timeline for engineering changes, releases, and merged pull requests.
- [x] Rebuild deterministic knowledge snapshots atomically from source ledgers.
- [ ] Add author-confirmed decision records and a review lifecycle.
- [ ] Add historical topic-map migrations and project snapshots.
- [ ] Introduce bounded LLM synthesis only after the evidence-linked deterministic layer is stable.

### Phase 4 — living portfolio
- [x] Generate project summaries from curated project descriptions and knowledge graph links.
- [x] Build a public-source-only portfolio snapshot with project, topic, milestone, and evidence references.
- [x] Generate a GitHub profile README draft without overwriting the public profile repository.
- [x] Include source-linked observed milestones and explicit provenance/methodology notes.
- [x] Fail closed on missing evidence lineage, private-source inclusion, or direct-publish configuration.
- [x] Persist drafts to the separate ingestion-state branch for review.
- [ ] Add author-confirmed capability claims and a claim-review lifecycle.
- [ ] Add semantic diffs between successive portfolio snapshots and stale-section detection.
- [ ] Add a human approval record before copying any generated content into the public profile.

### Phase 5 — written content production
- Generate article outlines, technical explainers, research notes, and platform adaptations from approved evidence bundles.
- Include source links, unresolved questions, and a claim-to-evidence map.
- Require editorial review before approval.
- Keep the existing PDF output available during migration.

### Phase 6 — audio and video production
- Produce a script and storyboard before rendering.
- Generate diagrams from structured descriptions.
- Create narrated video and audio briefing artifacts with transcripts and captions.
- Trace assets to source snapshot, script revision, voice/model version, and rendering settings.
- Generate audiovisual assets only for selected high-value changes or weekly episodes.

### Phase 7 — approval workspace
- [x] Add a human-triggered GitHub Actions review workflow for content and media.
- [x] Capture the authenticated GitHub actor as reviewer identity.
- [x] Require the exact current asset revision and evidence-ID set.
- [x] Enforce draft -> in_review -> approved/rejected and approved -> revoked transitions.
- [x] Persist a current approval projection plus append-only transition audit events.
- [x] Reject stale revisions, mismatched evidence, duplicate projections, and invalid state transitions.
- [x] Keep publish and scheduling actions absent.
- [ ] Add a browsable approval queue and rendered previews in the dashboard.
- [ ] Add claim-level accept/reject and inline edit feedback.
- [ ] Add stale-state reconciliation and notification summaries.

### Phase 8 — dashboard and operationalization
- Show repositories, milestones, research topics, new evidence, open questions, and stale portfolio sections.
- Show content/media status, pending reviews, cost, latency, and processing failures.
- Add observability, retention, backup, export, and recovery runbooks.
- Consider hosting only after the personal workflow is stable and maintenance costs are understood.

## Initial delivery sequence

| Order | Deliverable | Dependencies |
|---|---|---|
| 1 | Phase 0 foundation | Current repository |
| 2 | Repository registry and ingestion contracts | Phase 0 |
| 3 | Persistent event/evidence store | Phase 1 |
| 4 | Normalized engineering-change pipeline | Phases 1–2 |
| 5 | Cross-repository knowledge and portfolio snapshots | Phases 2–4 |
| 6 | Evidence-linked written content | Phases 2–5 |
| 7 | Audio/video generation | Phase 5 |
| 8 | Approval workspace and dashboard | Phases 4–7 |

## Explicit non-goals for the first release

- Automatic publishing, scheduling, DMs, or outbound messages.
- SaaS tenancy, billing, or user administration.
- Kubernetes, Kafka, microservice decomposition, or a large agent swarm.
- Treating commit count, LOC, or heuristic scores as engineering impact.
- Treating an LLM-generated statement as verified evidence.
- Replacing existing workflows before a tested migration path exists.

## Definition of done for the personal platform

The platform monitors configured repositories, preserves deduplicated history, explains meaningful changes with provenance, maintains a living portfolio and research index, generates written/audio/video drafts, and shows the evidence behind every claim. The user can edit, approve, reject, revoke, and audit content. External publication remains a separate, explicit capability and is not part of the initial release.

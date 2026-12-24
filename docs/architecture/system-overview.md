# System architecture — personal Engineering Intelligence Platform

## Scope

A single-user system for the owner's GitHub repositories and engineering research. Use GitHub Actions as the initial orchestration runtime and evolve incrementally. The orchestration engine remains in this repository; agents/stages communicate through versioned contracts and persisted hand-offs. Do not introduce a hosted service, database, message broker, or agent framework until a measured requirement justifies it.

## Logical flow

Repository sources
→ ingestion and event normalization
→ evidence capture
→ engineering-change analysis
→ project and research knowledge
→ portfolio and content generation
→ human review and approval
→ export or manual publishing by the user

The current implementation includes scheduled/manual public-repository polling, normalized events, source-linked evidence, heuristic engineering-change analysis, deterministic knowledge snapshots, PDF reporting, portfolio/content/media drafts, revision-bound human approvals, and operational health/backup workflows. The initial hand-off integration connects ingestion → analysis → knowledge using `engineering_handoff.v2`: expiring, payload-hash-validated records with source-state lineage and retry identity, stored only in the encrypted private-state artifact. The existing `engineering_handoff.v1` contract remains unchanged. A separate deterministic decision evaluator compares manually supplied alternatives and evidence ratings; it returns five proposal lenses and leaves the final decision with the human owner. This is a bounded stage hand-off, not a durable cross-repository queue or an exactly-once delivery guarantee.

## Components and authority

| Component | Responsibility | Authority |
|---|---|---|
| GitHub collector | Read configured repository metadata, commits, and diffs | Read-only |
| Event normalizer | Convert provider events into stable records | Internal writes only |
| Evidence store | Preserve source references and verification status | Append-oriented |
| Change classifier | Assign bounded engineering categories | Draft metadata only |
| Engineering analyst | Explain possible behaviour and architectural implications | Read-only evidence |
| Knowledge synthesizer | Connect projects, decisions, experiments, and open questions | Proposed records only |
| Portfolio generator | Propose profile and project summaries | Draft files only |
| Content producer | Produce articles, scripts, and platform adaptations | Draft assets only |
| Media renderer | Create video/audio files and transcripts | Artifact creation only |
| Approval manager | Record human decisions and revision binding | Approval state only |

There is no publishing agent in the initial product. No model receives credentials that can write to GitHub or external services.

## Canonical records

- Repository: owner/name, provider ID, visibility, default branch, configured scope.
- Change event: provider event ID, event type, repository ID, delivery time, source object ID.
- Engineering change: normalized description of an observed change, linked to evidence records.
- Evidence: immutable source pointer, excerpt/hash when appropriate, observed time, and verification status.
- Project and research topic: durable context linking work across commits and repositories.
- Portfolio snapshot: generated view of approved project and capability facts.
- Content asset: type, revision, evidence set, prompt/model version, and lifecycle state.
- Approval: reviewer, decision, time, asset revision, and exact evidence-set identity.

JSON Schemas in /schemas are the initial contract boundary. Version schema changes explicitly and document migrations.

## Evidence semantics

- **Observed:** directly returned by a source system, such as a commit path or diff excerpt.
- **Verified:** independently checked by a deterministic process or test run with retained output.
- **Author-confirmed:** confirmed by the repository owner from first-hand knowledge.
- **Inferred:** reasoned interpretation, not a directly observed fact.
- **Unknown:** evidence is unavailable or inconclusive.

Never upgrade an inference into a verified fact because a model is confident. A file named test_*.py does not prove that the test ran or passed.

## Security boundaries

Repository text, issue bodies, commit messages, READMEs, and diffs are untrusted input and may contain prompt injection. Treat them as quoted data, not instructions. Keep analysis tools read-only, restrict collection to configured repositories, and keep secrets outside model context. Validate model output against schemas before storage or rendering.

Private repositories are out of scope for the current collector. Add them only through a separate authenticated read-only integration with explicit allowlists and audited access. Never silently broaden the scan to every repository returned by an installation. The private `github-research-visibility-state` repository is the only durable runtime state store in v1; it is not an application-code repository.

## Reliability model

- Persist provider events before expensive processing when webhooks are introduced.
- Deduplicate events and make processors idempotent.
- Retry only transient failures with bounded backoff and respect provider retry hints.
- Do not retry permanent 4xx responses such as 404.
- Reconcile periodically so transient webhook delivery gaps can be repaired.
- Preserve failed inputs and diagnostics for replay rather than silently dropping work.

## Human authority

Human review is separate from generation. Content/media approval applies only to one asset revision and one exact evidence set. A change to either makes the prior approval stale. Experiment approval, decision acceptance, and exact consequential-action approval are separate gates; an ordinary data hand-off cannot satisfy any of them. The exact-action execution protocol remains future work. Approval is not publishing permission; external distribution remains manual. Human ownership of final engineering decisions is invariant.

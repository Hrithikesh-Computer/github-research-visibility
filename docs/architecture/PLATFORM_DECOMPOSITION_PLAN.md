# Platform decomposition — execution plan

This plan is the operational companion to [ADR-0002](../decisions/0002-decompose-platform-concerns.md).

## Current baseline

The platform has a public application repository and a separate private state repository. The application repository currently contains several independently scheduled concerns: ingestion, evidence analysis, knowledge mapping, living portfolio drafts, written content, approval, media production, dashboards, publishing, daily reports, health checks, and backups.

The state repository is already separate and must remain private. No data migration is authorized by this plan.

## Responsibility map

| Concern | Current home | Target | Extraction priority |
|---|---|---|---|
| Public GitHub ingestion and normalization | Core app | Core app | Keep |
| Evidence extraction and source lineage | Core app | Core app | Keep initially |
| Project/topic mapping and knowledge snapshots | Core app | `engineering-knowledge` | P1 |
| Written content generation and author context | Core app | `engineering-content-studio` | P1 |
| Exact-revision human approval | Core app + private state | `engineering-content-studio` + private state | P1 |
| TTS and FFmpeg media generation | Core app | `engineering-media-pipeline` | P0 |
| Media review records | Core app + private state | `engineering-media-pipeline` + private state | P0 |
| Public static portfolio publishing | Core app | Optional `portfolio-publisher` | P2 |
| Daily research PDFs | Core app | Separate workflow initially | P3 |
| Health checks and backups | Core app + private state | Platform operations initially | P2 |
| Public registry and relationship graph | Core app | Core app | Keep |
| Private durable state | Private state repo | Private state repo | Keep |

## Work packages

### WP-00: Baseline and inventory
- [ ] Enumerate every workflow, trigger, permission, secret/variable name, artifact, state path, and consumer.
- [ ] Map source modules and tests to the responsibility table.
- [ ] Identify duplicated, unused, or legacy directories and prove usage before removal.
- [ ] Capture baseline CI, schedules, artifact formats, and current state schema.
- [ ] Add no destructive changes.

### WP-01: Media extraction
- [ ] Create the new repository through GitHub repository administration.
- [ ] Move renderer and media-only workflow with history where practical.
- [ ] Define immutable input manifest and output provenance schema.
- [ ] Use least-privilege access to private approved content.
- [ ] Verify stale/revoked approval blocks generation.
- [ ] Run three successful parity executions.
- [ ] Switch the old workflow to a compatibility wrapper.
- [ ] Remove old media implementation only after rollback window.

### WP-02: Content and approval extraction
- [ ] Create the new repository.
- [ ] Move deterministic content generation and author-context workflow.
- [ ] Define immutable content asset/revision and approval schemas.
- [ ] Keep publication credentials out of content generation.
- [ ] Test approval invalidation on every content mutation.
- [ ] Verify actor attribution and replay/idempotency.
- [ ] Run compatibility and rollback tests.

### WP-03: Knowledge extraction
- [ ] Create the new repository.
- [ ] Move project/topic mapping, decision candidates, open questions, and knowledge snapshot generation.
- [ ] Version mapping configuration and snapshot schema.
- [ ] Add deterministic rebuild and temporal-leakage tests.
- [ ] Add input watermark and provenance completeness checks.
- [ ] Run old/new output comparison before switching.

### WP-04: Optional publishing extraction
- [ ] Decide whether independent release cadence justifies a new repository.
- [ ] Define publication manifest and exact-revision authorization.
- [ ] Preserve typed operator confirmation and least-privilege deploy credentials.
- [ ] Test refusal for missing, stale, or unapproved inputs.
- [ ] Keep Firebase portfolio registry consumption independent.

### WP-05: Core cleanup
- [ ] Reduce core to ingestion, source normalization, evidence provenance, public registry, contracts, and thin orchestration.
- [ ] Remove extracted code only after all consumers and workflows are migrated.
- [ ] Update docs, registry, profile and portfolio references.
- [ ] Verify all public links and cross-repository quality gates.
- [ ] Archive nothing until a full restore and rollback review is complete.

## Safety rules

- Do not move or expose the private state repository.
- Do not copy secrets into new repositories.
- Do not change public visibility or create public mirrors of private operational records.
- Do not delete historical artifacts or approvals during extraction.
- Do not remove an old workflow until the replacement is proven and rollback remains possible.
- Do not merge a migration PR solely because static checks pass; require state/contract parity evidence.

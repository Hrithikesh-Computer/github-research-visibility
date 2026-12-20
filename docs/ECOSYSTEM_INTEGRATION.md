# Ecosystem Integration

This repository owns the evidence-ingestion and knowledge-mapping workflow. It does not own project source code, portfolio rendering, or private application data.

## Five-phase operating model

1. **Registry:** `config/project_registry.json` is the curated public-project catalog. `config/project_relationships.json` describes typed links. `config/repositories.json` remains the ingestion allowlist.
2. **Research intelligence:** ingestion remains restricted to enabled public repositories. Curated project metadata is distinct from event ingestion. Private project descriptions and operational state belong only in the private state repository.
3. **Portfolio synchronization:** portfolio consumers may use only reviewed, approved, public project records. GitHub Pages and Firebase should consume the same versioned export contract; neither should independently infer project status.
4. **Engineering standards:** project evidence, limitations, status, architecture and reproducibility remain canonical in source repositories. This repository validates its registry and relationships.
5. **Publishing loop:** derived notes and social adaptations remain drafts until the existing exact-revision human approval workflow authorizes publication.

## Data ownership

| Data | Canonical owner | Public export |
|---|---|---|
| Source code and tests | Individual project repository | Only source links and reviewed descriptions |
| Research methods | research-prerequisites | Public guide and link |
| Ingestion events and checkpoints | Private state repository | No |
| Evidence and engineering-change records | Private state repository | Only approved claim-level references |
| Public project catalog | This repository | Yes, after review |
| Private project metadata | Private state repository | No, unless separately reviewed and explicitly approved |
| Website presentation | Portfolio frontend | Yes |
| Contact submissions | Portfolio backend | No |
| Social adaptations | Approval workflow | Only after exact-revision approval |

## Safety invariants

- Never enable private repository ingestion as part of this integration.
- Never put private repository names, paths, source excerpts, credentials, event records or operational state in public registry files.
- A public project description does not imply that its tests passed, it is deployed, or it has production impact.
- Project lifecycle status and evidence maturity are separate dimensions.
- Keep canonical technical details in their source repositories; link rather than copy.
- Do not deploy Firebase or GitHub Pages from generated drafts.
- Preserve existing typed publishing confirmation and exact-revision approval gates.

## Portfolio export contract

A future exporter may produce a versioned JSON document from approved records. It must:
1. validate against the project registry schema;
2. include only records with `visibility=public`;
3. require a human-reviewed revision identifier and approval reference;
4. retain canonical repository and evidence URLs;
5. include limitations and last-reviewed metadata;
6. write identical content bytes to GitHub Pages and Firebase input locations, or record a content hash proving equivalence.

This document defines the integration contract. It does not claim that Firebase deployment, social publishing, or private-project ingestion has been wired by this change.

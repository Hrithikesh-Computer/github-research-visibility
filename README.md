# GitHub Research Visibility

> **Portfolio pillar 04 — Research intelligence and engineering automation.** A personal, evidence-led engineering intelligence workspace. It collects public GitHub repository activity, preserves normalized events, derives source-linked engineering changes, builds a cross-repository knowledge layer, and generates review-only portfolio and content drafts.


## Automated quality gates

The [cross-repository quality gate](docs/CROSS_REPOSITORY_QUALITY_GATE.md) checks public registry privacy boundaries, live repository visibility, README links, CI badge targets, profile links, and the deployed portfolio endpoint on relevant changes and a weekly schedule.

## Pipeline

1. Repository ingestion polls configured public repositories for commits, pull requests, releases, and issues.
2. Evidence analysis builds source-linked evidence and deterministic engineering-change records.
3. Engineering knowledge maps changes to projects/research topics, decision candidates, recurring themes, open questions, and observed milestones.
4. The living portfolio generator creates a public-only profile README draft without writing to the profile repository.
5. The content generator creates technical notes and social/article adaptations with a claim-to-evidence ledger.
6. The media generator creates AI-narrated audio and 16:9 motion-graphics videos only from revision-matched approved content.

## Content and media production

The written-content generator is deterministic and does not require an LLM. The optional media workflow calls a hosted TTS provider and uses FFmpeg to assemble narrated motion-graphics video. It runs manually on a GitHub-hosted Ubuntu runner, using FFmpeg and DejaVu fonts. Generated media and review records are persisted as private drafts in the separate state repository and also uploaded as a temporary Actions artifact. It requires an approved article revision and exact evidence lineage, and creates a second media-review record.

Hosted free tiers have provider-specific rate limits, quotas, model/voice availability, and licensing terms. Check the current provider documentation before use. The configuration limits each run to one approved asset and 450 narration characters, keeping it to one anonymous free-tier TTS request.

See `config/content.json`, `config/media.json`, `docs/runbooks/content-production.md`, and `docs/runbooks/ai-media-production.md`. For the human authoring stage, follow [`docs/content-author-context-workflow.md`](docs/content-author-context-workflow.md) and copy [`templates/content-author-context.md`](templates/content-author-context.md).

## Publishing safety

Generated content and media remain drafts until a human records the appropriate exact-revision approval. The separate portfolio deployment workflow requires a typed `PUBLISH` confirmation and refuses to deploy when no eligible approved articles exist. No AI component can approve its own work, publish content, or schedule social posts.

## Operating guide

See [the end-to-end user guide](docs/END_TO_END_USER_GUIDE.md) for setup, workflow schedules, private-state operations, content review, exact-revision approvals, media generation, GitHub Pages publishing, and troubleshooting.

## Cross-repository ecosystem

This repository maintains the curated public project catalog and typed relationship graph for the wider engineering portfolio:

- [config/project_registry.json](config/project_registry.json) — canonical public project metadata, evidence links, lifecycle status, and limitations.
- [config/project_relationships.json](config/project_relationships.json) — typed relationships between projects; these describe research or navigation links, not runtime dependencies.
- [docs/ECOSYSTEM_INTEGRATION.md](docs/ECOSYSTEM_INTEGRATION.md) — data ownership, public/private boundaries, five-phase operating model, and publishing contract.

The curated catalog is deliberately separate from config/repositories.json, which controls activity ingestion. A project can be listed publicly without being polled for events. Private repositories and private operational state are excluded from the public catalog. The Firebase portfolio frontend fetches the canonical registry directly from this repository's main branch and renders its public project cards; the GitHub Pages publication workflow consumes the same registry and relationship graph when an operator explicitly dispatches it with the required `PUBLISH` confirmation. These are separate consumers with different refresh and publication controls.

## Citing this work

If you use this project in research or engineering work, cite the software. GitHub can render the citation metadata from [CITATION.cff](CITATION.cff).

**BibTeX (repository citation):**

```bibtex
@software{nimje_github_research_visibility,
  author = {Ritikesh Nimje},
  title  = {GitHub Research Visibility},
  url    = {https://github.com/Hrithikesh-Computer/github-research-visibility}
}
```

The original work in this repository is licensed under the MIT License; see [LICENSE](LICENSE). Third-party dependencies remain under their respective licenses and are not relicensed by this notice. No DOI is claimed for the moving repository branch; cite an archived release if a DOI becomes available.

## Portfolio presentation

Public-facing portfolio copy follows the [canonical brand system](https://github.com/Hrithikesh-Computer/Hrithikesh-Computer/blob/main/docs/BRAND_SYSTEM.md). Repository-specific technical terminology, evidence boundaries, and operating instructions remain authoritative here.


## Profile claim provenance

The curated [profile claim register](config/profile_claims.json) maps each public-facing engineering claim to its source repository, evidence files, maturity label, and explicit limitation. Run the local contract check with:

```bash
python scripts/check_profile_claims.py
```

To verify that every evidence path currently resolves on the source repository's `main` branch:

```bash
GH_TOKEN=<read-only-public-repository-token> python scripts/check_profile_claims.py --verify-remote
```

The check validates provenance structure and file existence. It cannot establish that claim wording is semantically true or that local/synthetic evidence represents production behavior; human review remains required.

### Claim path

```mermaid
flowchart LR
  R[Public source repositories] --> E[Evidence files]
  E --> C[Claim register]
  C --> V[Registry and path contract]
  V --> X[Remote file-existence check]
  X --> H[Human review]
  H --> D[Approved draft]
  V -->|invalid| F[Fail closed]
  X -->|missing| F
```

### How it breaks / non-goals

| Failure or boundary | Expected behavior | What the gate does not establish |
|---|---|---|
| Claim points to an unlisted or private repository | Reject the claim | No private-repository disclosure or inferred access |
| Evidence path is unsafe or missing | Reject locally or fail remote verification | No guarantee that the linked code proves the wording |
| Maturity label is unsupported | Reject the claim record | A maturity label is not independent validation |
| Source file exists but claim is overstated | Keep human review as the decision point | No semantic fact-checking or production-readiness proof |
| Draft is generated | Keep it review-gated | No automatic social publication or account-level profile update |



## Verified technical note

See [evidence-governed-pipeline.md](docs/engineering-notes/evidence-governed-pipeline.md) for the architecture, proof anchors, failure boundaries, and pending measurements.
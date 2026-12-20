# Cross-repository quality gate

The `cross-repository-quality.yml` workflow checks the curated public engineering ecosystem. It runs for relevant registry/validator changes, on a weekly schedule, and through manual dispatch.

## What it checks

- The registry privacy policy remains public-only; private ingestion and private-data export remain disabled.
- Every project relationship references registered project IDs, uses a declared relationship type, has a rationale, and is unique and non-self-referential.
- Every declared registry repository belongs to `Hrithikesh-Computer` and GitHub confirms that it is public.
- Each public repository has a readable README.
- GitHub links in README files stay within the declared public ecosystem and referenced files, directories, issues, pull requests, and releases resolve.
- Inline Markdown links in README and Markdown under `docs/` resolve inside their source repository.
- Evidence ledgers use the declared claim/evidence/maturity/last-verified structure and include explicit limitations.
- The evidence gate checks structure and traceability, not semantic truth; a human must still review each claim.
- CI badges refer to workflow files that exist in that repository.
- Registry project names have a minimal lexical overlap with their canonical README.
- The public GitHub profile README links to each registry project.
- The public portfolio endpoint returns an HTML document.

## Privacy boundary

The gate starts with `config/project_registry.json` and reads only repositories declared there. It does not enumerate the account's repositories, discover private repositories, read private portfolio source, or ingest private operational state. The portfolio source is private; only its public deployed URL is checked.

The gate does not claim semantic equivalence between a registry summary and implementation. The name/README overlap check is a low-cost drift signal, not an AI judgement or proof of correctness. Project claims still require human review of source evidence.

## Running locally

```bash
python scripts/check_cross_repository_quality.py
```

For authenticated GitHub API requests, set `GH_TOKEN` or `GITHUB_TOKEN` to a read-only token with access to the public repositories. GitHub Actions uses the workflow-scoped `GITHUB_TOKEN` with `contents: read`.

## Failure behavior

The job fails closed when a declared public repository is not public, a checked link cannot be resolved, a CI badge names a missing workflow, or the registry privacy policy changes unexpectedly. Rate limits and transient GitHub/network failures also fail the run; rerun after the service recovers rather than bypassing validation.


Human review is required for claim meaning and evidence maturity. Use [the evidence claim review checklist](EVIDENCE_CLAIM_REVIEW_CHECKLIST.md) before promoting project claims into public-facing summaries.


## Public documentation privacy review

The documentation scan applies the same public-registry boundary to Markdown links under `docs/` as it does to README links. A link to a repository outside the public registry fails the gate even if that repository is otherwise publicly accessible. Keep private application implementation details out of public documentation; describe only the relevant architectural boundary and verification caveats.


The portfolio is verified only through its public deployed URL. Its source repository is private and must never be added to the public supporting-repository allowlist or fetched by this workflow. Public documentation must not link to private portfolio source or pull requests.

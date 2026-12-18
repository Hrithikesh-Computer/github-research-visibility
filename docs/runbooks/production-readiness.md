# Phase 13 — Production readiness gate

## What this gate verifies

- Required pipeline, media, backup, metrics, and dashboard files exist.
- Repository, knowledge, portfolio, and content configuration JSON parses.
- Private repository ingestion remains disabled at both registry and global levels.
- Direct publishing and private-source use remain disabled in portfolio/content policy.
- Every Python script compiles.
- GitHub Actions validates dashboard JavaScript with Node and workflow YAML with Ruby.
- The complete unittest suite passes.

## Runtime readiness report

`scripts/production_readiness.py` writes a JSON report with:
- `blocked`: a critical code/configuration/privacy invariant failed.
- `ready_with_warnings`: static checks pass, but runtime credentials or persisted state are not configured.
- `ready`: all checks pass, including runtime prerequisites detected in the current process.

Credential values are never read into the report or printed. Presence only is checked.
A missing `GITHUB_TOKEN`, local state directory, or `OPENAI_API_KEY` is a warning rather than a false claim of successful deployment. CI intentionally does not receive production secrets.

## Operational limits

This is a static and local-environment readiness gate, not proof that GitHub API access,
state-branch persistence, external media generation, or recovery has succeeded. Those
require explicit post-merge manual workflow runs and review of their artifacts.

No external publishing or scheduling is enabled by this phase.

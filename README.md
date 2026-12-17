# GitHub Research Visibility

A weekly, evidence-led workflow for turning activity across all accessible public GitHub repositories for the configured owner into a human-reviewed research visibility packet.

## What it does

- Discovers public repositories dynamically at run time; excludes archived repositories and forks.
- Reads repository descriptions, primary language metadata, README context, and up to three recent commits per repository.
- Retrieves changed file paths and available commit diff excerpts, then links the underlying source evidence.
- Creates one weekly GitHub issue with repository-level evidence and tailored starting drafts for LinkedIn, X, Instagram, DEV/Hashnode, and Threads.
- Keeps claims conservative: repository metadata and diffs are evidence to inspect, not proof of tests passing, production deployment, business impact, or correctness.

## Schedule

GitHub Actions runs every Monday at **04:37 UTC (10:07 India Standard Time)**. You can also run it manually from the Actions tab using **Run workflow**.

Scheduled workflows are evaluated from the repository's default branch. Keep the workflow file on `main`.

## Setup and permissions

The workflow uses the automatically provided `GITHUB_TOKEN`; no external AI API key or social-platform credential is required.

The workflow declares only:
- `contents: read` to check out this repository.
- `issues: write` to create the review issue.

The public repository inventory is fetched from GitHub's public REST API. The token is not used to access private repositories. The scan is capped at 1,000 discovered repositories per run to avoid runaway pagination.

## Review quality and limitations

The generator reads README files, GitHub language metadata, recent commit metadata, changed paths, and available patch excerpts. GitHub may omit patches for large or binary files. The report is an evidence-gathering and editorial aid—not an AI code reviewer, security audit, test runner, benchmark, or independent verification of claims. Drafts deliberately ask the author to add problem context, trade-offs, and validation rather than inventing those details.

Before approving a draft:
1. Open the source commit and changed files.
2. Verify the technical interpretation against the actual implementation.
3. Add test or benchmark results only if they were actually run.
4. Remove confidential, customer, employer, or security-sensitive details.
5. Confirm that every claim is appropriate for public release.

## Approval and publishing boundary

**This project does not publish, schedule, or send anything.** The weekly issue is an editorial review packet only. Checking its approval boxes or commenting does not trigger publishing. Social accounts are not connected by this repository.

If publishing is ever added, it must be a separate workflow with explicit approval for the specific content and destination. Do not add social credentials to this draft-only workflow.

## Publishing operations

See [PUBLISHING_RUNBOOK.md](PUBLISHING_RUNBOOK.md) for the per-platform workflow, account connection limitations, explicit approval rules, and performance tracking. The GitHub workflow remains draft-only; it never publishes or schedules social content.

## First-run verification

1. Open the **Actions** tab and confirm that **Weekly research visibility** is listed.
2. Use **Run workflow** to start a manual test.
3. Confirm the run succeeds.
4. Open **Issues** and inspect the generated review packet and source evidence links.

## Repository structure

- `.github/workflows/weekly-research-visibility.yml` — scheduled and manual workflow.
- `scripts/generate_visibility_report.py` — public repository discovery, README/commit evidence collection, and review-issue generation.

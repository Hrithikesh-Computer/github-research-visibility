# GitHub Research Visibility

A weekly, evidence-linked workflow for turning activity across your public GitHub repositories into a review packet for research-focused visibility.

## What it does

- Discovers public repositories for the configured GitHub owner at run time.
- Excludes archived repositories and forks.
- Collects up to five recent commits per repository.
- Creates one weekly GitHub issue with repository evidence and draft starting points for LinkedIn, X, Instagram, DEV/Hashnode, and Threads.
- Keeps factual claims conservative: commit messages are evidence of repository activity, not proof of implementation outcomes.

## Schedule

GitHub Actions runs every Monday at **04:37 UTC (10:07 India Standard Time)**. You can also run it manually from the Actions tab using **Run workflow**.

Scheduled workflows are evaluated from the repository's default branch. Keep the workflow file on `main`.

## Setup and permissions

The workflow uses the automatically provided `GITHUB_TOKEN`; no external AI API key or social-platform credential is required.

The workflow declares only:
- `contents: read` to check out this repository.
- `issues: write` to create the review issue.

The public repository inventory is fetched from GitHub's public REST API. The token is not used to access private repositories.

## Approval and publishing boundary

**This project does not publish, schedule, or send anything.** The weekly issue is an editorial review packet only. Checking its approval boxes or commenting does not trigger a publish action.

If publishing is ever added, it must be a separate workflow with explicit approval for the specific content and destination. Social accounts are not connected by this repository.

## First-run verification

1. Open the **Actions** tab and confirm that **Weekly research visibility** is listed.
2. Use **Run workflow** to start a manual test.
3. Confirm the run succeeds.
4. Open **Issues** and inspect the generated review packet and evidence links.

If Actions are disabled for the repository, enable them in the repository's Actions settings. No social credentials should be added for this draft-only workflow.

## Repository structure

- `.github/workflows/weekly-research-visibility.yml` — scheduled and manual workflow.
- `scripts/generate_visibility_report.py` — public-repository discovery and review-issue generation.

## Scope

This is a deterministic first version, not an AI content strategist. Drafts are templates seeded by recent commit messages; review and enrich them before using them. The current inventory endpoint returns up to 100 repositories per page and follows pagination.

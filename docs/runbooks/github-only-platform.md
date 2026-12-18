# GitHub-only platform architecture

## Deployment boundary

This repository is public. Every branch, commit, pull request, issue, workflow artifact and file in this repository is potentially visible to the public. In particular, the existing \`ingestion-state\` branch is **not private storage**. It contains content manifests, approval projections and engineering research records.

Do not place confidential, personal, employer/customer-sensitive, or unpublished material in this repository or any branch of it. A branch name, hidden directory, GitHub Actions artifact, or draft pull request does not make data private.

## Target architecture

- **Public code repository:** this repository; platform source, schemas, tests and workflow definitions.
- **Private state repository:** a separate private GitHub repository; ingestion history, evidence, generated drafts, approval records and media manifests.
- **GitHub Actions:** hosted Ubuntu runners for scheduled/manual processing and static-site builds.
- **GitHub Pages:** public approved-content portfolio only.
- **Pull requests:** review platform code changes. Content approvals remain exact-revision workflow decisions in the private state repository.
- **GitHub Releases:** optional versioned media distribution after separate human media approval.

No Cloudflare, external hosting service, database, or self-hosted runner is required for the target architecture.

## Required one-time GitHub setup

Create a separate **private** repository under the same GitHub account, for example \`github-research-visibility-state\`. Do not create it as public. The GitHub connector used for code changes cannot create a private repository in this workflow, so create it in GitHub's New repository page.

Then configure the public code repository's Actions settings:

1. Add repository variable `STATE_REPOSITORY` with the exact private repository name: `Hrithikesh-Computer/github-research-visibility-state`.
2. Add repository secret `STATE_REPOSITORY_READ_TOKEN` using a fine-grained token with **Contents: read** access to only the private state repository. This is used by dashboard and public-site build jobs.
3. Add repository secret `STATE_REPOSITORY_WRITE_TOKEN` using a separate fine-grained token with **Contents: read and write** access to only the private state repository. This is used by ingestion, analysis, content, approval, portfolio and media-draft workflows.
4. Keep both tokens scoped only to this one private repository, with Metadata: read. Never paste either token into chat, workflow files, or browser JavaScript. These credentials are used only by scheduled/manual workflows, not pull-request jobs.
5. Enable GitHub Pages for this public code repository, using **GitHub Actions** as the build/deployment source; do not dispatch publishing until the private-state configuration and public content review are complete.
6. Keep the private state repository's default branch private and grant access only to the account and required automation identity.

The state token is read-only for the public publishing workflow. State-writing workflows need a separate credential scoped to the private state repository; do not reuse a read-only token for writes.

## Public portfolio workflow

\`.github/workflows/publish-approved-portfolio.yml\` is manually dispatched from \`main\`. It checks out trusted code from this repository and the configured private state repository, builds a static site, and deploys it to GitHub Pages.

The builder publishes an asset only when all of these checks pass:

- An approval projection exists for the exact current \`asset_id\` and \`asset_revision\`.
- Its state is exactly \`approved\`.
- The approval evidence-ID set exactly matches the current content manifest.
- The body file is inside the expected assets directory and its SHA-256 matches the manifest.
- Every content claim resolves to evidence in the state ledger with a valid HTTP(S) source URL.
- The claims collectively cover the asset's declared evidence-ID set.

Draft, in-review, rejected, revoked, stale, malformed, tampered, or evidence-incomplete assets are excluded. The output contains only approved articles and their public source links; it does not contain the draft queue, evidence ledger, private operational data, or approval history.

This is a public publishing action. Dispatch it only after reviewing the publication manifest and confirming that each approved asset is suitable for public release. A content approval is necessary but does not remove the need for a final publication check.

## Current migration requirement

The current ingestion and approval workflows still use the \`ingestion-state\` branch in this public repository. They must be migrated to the private state repository before this platform can be considered private or safe for unpublished content.

Migration must be done deliberately:

1. Create the private state repository.
2. Copy the current state snapshot into it using a trusted local Git operation.
3. Verify commit history, manifests, evidence references, approval records and media file hashes.
4. Configure `STATE_REPOSITORY`, `STATE_REPOSITORY_READ_TOKEN` and `STATE_REPOSITORY_WRITE_TOKEN` in the public code repository.
5. Merge the workflow migration only after review, then manually run a low-risk read/write smoke test and reconcile all records against the private snapshot.
6. Verify the publishing workflow builds from private state, but do not deploy the public site until a separate explicit publication decision.
7. Only after successful workflow verification, remove the old public state branch in a separate reviewed change and assess whether its historical content requires further remediation.

Deleting the public branch does not erase copies from forks, clones, caches, or Git history. If the branch contains material that should never have been public, treat it as a disclosure and assess whether history rewriting and credential rotation are required. Do not rewrite history without a separately reviewed migration plan.

## GitHub-only limits

GitHub Pages is static public hosting, not a private authenticated editing backend. This architecture deliberately keeps the private workspace in GitHub's authenticated repository, Actions and review interfaces. It does not embed a GitHub token in browser JavaScript or claim to provide a private browser-based editor.

GitHub Actions artifacts are temporary and subject to retention/usage limits. Durable source records belong in the private Git repository; large media should use GitHub Releases or another explicitly selected GitHub storage mechanism, subject to GitHub's current limits.

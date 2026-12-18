# Hosting decision

The platform uses GitHub only. Cloudflare Pages and Cloudflare Access are not part of the selected architecture.

See [GitHub-only platform architecture](github-only-platform.md) for the deployment boundary, private-state repository requirement, GitHub Pages workflow, and migration steps.

Important: the current repository is public, including its branches. The existing `ingestion-state` branch is not private. Do not use it for confidential or unpublished material. The private-state migration must be completed before the platform can be considered safe for private drafts.

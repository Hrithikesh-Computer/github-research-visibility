# Engineering Intelligence Dashboard

Read-only static dashboard for configured public engineering records: projects, observed changes, research candidates, evidence, content drafts, media manifests and approvals.

## Build
From the repository root, with the ingestion-state branch materialized as data/ingestion:

    python dashboard/build_dashboard.py --repository-config config/repositories.json --state-dir data/ingestion --output-dir dashboard-site

## Serve locally

    python -m http.server 8000 --directory dashboard-site

Open http://localhost:8000. The dashboard uses fetch() and therefore needs an HTTP server.

## Privacy and authority
- Only enabled public repositories in config/repositories.json are included.
- Private repositories and unlinked records are excluded.
- The snapshot embeds draft text for preview; do not publish the generated artifact publicly.
- No credentials are embedded in the site.
- The dashboard is read-only. It cannot approve, publish, schedule, merge, or write to GitHub.
- Approval is performed separately through the authenticated GitHub Actions workflow.

## Limitations
This is a generated snapshot, not a live database. Media metadata is shown; media binaries remain in the separate media artifact. Draft Markdown is displayed as plain text.

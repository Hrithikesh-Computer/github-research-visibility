# Engineering Intelligence Dashboard quick start

This repository already includes a read-only, interactive static dashboard. It is generated from the public repository registry and a separately materialized ingestion-state directory.

## Build

From the repository root:

```bash
python dashboard/build_dashboard.py --repository-config config/repositories.json --state-dir data/ingestion --output-dir dashboard-site
```

The `data/ingestion` directory must contain the normalized state files produced by the ingestion workflow. If the state is stored in the private state repository or a separate branch, materialize it locally before running the builder. Do not commit private state, tokens, credentials, or unreviewed content.

## Run locally

```bash
python -m http.server 8000 --directory dashboard-site
```

Open `http://localhost:8000`.

## Included views

- Engineering overview and pipeline snapshot
- Public repositories and observed changes
- Research topics, patterns and open questions
- Written-content drafts with evidence references
- Media review status
- Approval queue and operational activity

The dashboard is a generated snapshot, not a live database. It is read-only: approval and publishing remain separate, authenticated, human-controlled workflows. A local export or preview does not approve or publish anything.

See [dashboard README](README.md) and the root [end-to-end user guide](../docs/END_TO_END_USER_GUIDE.md) for the full operating model.

# Phase 9 — Operational reliability

## Workflow health
Run `python scripts/collect_operational_metrics.py` with `GITHUB_TOKEN` and
`GITHUB_REPOSITORY`. The collector records bounded workflow-run history,
success/failure counts, durations, and links to failed runs. It does not collect
job logs or persist credentials. Cost is explicitly reported as unavailable.

## State backup
Create a private local backup:

```bash
python scripts/backup_ingestion_state.py create --source data/ingestion --output backup.tar.gz
python scripts/backup_ingestion_state.py verify --archive backup.tar.gz
python scripts/backup_ingestion_state.py restore --archive backup.tar.gz --destination restored-state
```

Restore requires an empty destination. Verification checks the manifest, path
safety, file sizes, and SHA-256 checksums before writing files. Symlinks are
rejected. Do not upload backups to a public repository or public artifact.

## Automation
The `operational-health.yml` workflow runs daily or manually and stores output
as a private GitHub Actions artifact for 14 days. This is a short-retention
operational artifact, not a durable disaster-recovery system. Long-term backups,
offsite replication, encryption-at-rest policy, and automated restore drills
remain deployment work.

## Approval integrity
Approval invalidation remains enforced by the existing revision-bound approval
workflow. Phase 9 does not bypass or auto-grant approvals.

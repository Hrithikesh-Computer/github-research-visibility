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

## Automated recovery verification
The persistent-ingestion workflow creates a checksum-manifested archive before
persisting updated state. It verifies the archive, restores it into a temporary
directory, compares SHA-256 hashes for every source/restored file, and runs the
integrity auditor against the restored copy. The live state directory is never
used as the restore destination.

Integrity reports are written to
`data/ingestion/operations/integrity_report.json` and archived as immutable,
timestamped files under `data/ingestion/operations/integrity-history/`. The
latest report is a convenience pointer; history files are retained on the
dedicated state branch.

The recovery drill is an automated consistency check, not an offsite disaster
recovery guarantee. Long-term offsite replication and independent retention
remain deployment work.

## Automation
The `operational-health.yml` workflow runs daily or manually and stores output
as a private GitHub Actions artifact for 14 days. This is a short-retention
operational artifact, not a durable disaster-recovery system.

## Approval integrity
Approval invalidation remains enforced by the existing revision-bound approval
workflow. Phase 9 does not bypass or auto-grant approvals.

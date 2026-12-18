#!/usr/bin/env python3
"""Run a non-destructive backup/restore integrity drill for ingestion state."""
from __future__ import annotations

import argparse
import datetime
from datetime import timezone
import hashlib
import json
import tempfile
from pathlib import Path

try:
    from .audit_ingestion_integrity import audit
    from .backup_ingestion_state import create_backup, restore_backup, verify_backup
except ImportError:
    from audit_ingestion_integrity import audit
    from backup_ingestion_state import create_backup, restore_backup, verify_backup


def file_hashes(root: str | Path) -> dict[str, str]:
    base = Path(root)
    return {
        path.relative_to(base).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(base.rglob("*"))
        if path.is_file()
    }


def run_drill(state_dir, repository_config):
    source = Path(state_dir)
    with tempfile.TemporaryDirectory(prefix="ingestion-recovery-") as temporary:
        root = Path(temporary)
        archive = root / "ingestion-state.tar.gz"
        restored = root / "restored"
        before = file_hashes(source)
        manifest = create_backup(source, archive)
        verified = verify_backup(archive)
        restore_backup(archive, restored)
        after = file_hashes(restored)
        if before != after:
            raise RuntimeError("Restored state does not match source file hashes")
        audit_result = audit(restored, repository_config, backup_path=archive)
        return {
            "schema_version": 1,
            "completed_at": datetime.datetime.datetime.now(timezone.utc).isoformat(),
            "status": "passed" if audit_result["status"] != "failed" else "failed",
            "source_file_count": len(before),
            "restored_file_count": len(after),
            "backup_file_count": manifest["file_count"],
            "backup_verified": verified["verified"],
            "file_hashes_match": before == after,
            "restored_integrity_status": audit_result["status"],
            "restored_integrity_summary": audit_result["summary"],
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", default="data/ingestion")
    parser.add_argument("--repository-config", default="config/repositories.json")
    parser.add_argument("--output", default="data/ingestion/operations/recovery_drill.json")
    args = parser.parse_args()
    result = run_drill(args.state_dir, args.repository_config)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2, sort_keys=True))
    if result["status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()

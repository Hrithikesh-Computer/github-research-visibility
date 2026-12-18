#!/usr/bin/env python3
"""Audit ingestion ledgers, repository checkpoints, evidence links and backups."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

try:
    from .backup_ingestion_state import verify_backup
except ImportError:  # Executed directly by the workflow script.
    from backup_ingestion_state import verify_backup


def read_json(path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Invalid JSON in {path}: {exc}") from exc


def read_jsonl(path):
    rows = []
    if not path.exists():
        return rows
    with path.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"Malformed JSONL at {path}:{number}: {exc}") from exc
            if not isinstance(row, dict):
                raise RuntimeError(f"Expected object at {path}:{number}")
            rows.append(row)
    return rows


def audit(state_dir, repository_config, backup_path=None, now=None, stale_after_hours=48):
    state = Path(state_dir)
    config = read_json(Path(repository_config), {})
    if config.get("schema_version") != 1:
        raise RuntimeError("Unsupported repository registry schema")
    public = {
        row["full_name"]
        for row in config.get("repositories", [])
        if row.get("enabled", True)
        and row.get("visibility", "public") == "public"
        and row.get("full_name")
    }

    events = read_jsonl(state / "events.jsonl")
    evidence = read_jsonl(state / "evidence.jsonl")
    changes = read_jsonl(state / "engineering_changes.jsonl")
    milestones = read_jsonl(state / "milestones.jsonl")
    checkpoints = read_json(state / "state.json", {"schema_version": 1, "repositories": {}})
    if not isinstance(checkpoints, dict) or checkpoints.get("schema_version") != 1:
        raise RuntimeError("Invalid ingestion checkpoint schema")
    repo_checkpoints = checkpoints.get("repositories", {})
    if not isinstance(repo_checkpoints, dict):
        raise RuntimeError("Invalid repository checkpoint map")

    findings = []
    event_ids = [row.get("event_id") for row in events]
    seen = set()
    duplicates = []
    for event_id in event_ids:
        if not isinstance(event_id, str) or not event_id:
            findings.append({"severity": "error", "code": "invalid_event_id", "message": "Event without a valid event_id"})
        elif event_id in seen:
            duplicates.append(event_id)
        else:
            seen.add(event_id)
    if duplicates:
        findings.append({"severity": "error", "code": "duplicate_event_ids", "count": len(duplicates), "examples": duplicates[:10]})

    for row in events:
        repo = row.get("repository")
        if repo not in public:
            findings.append({"severity": "error", "code": "event_outside_public_allowlist", "repository": repo})
    for repo in repo_checkpoints:
        if repo not in public:
            findings.append({"severity": "error", "code": "checkpoint_outside_public_allowlist", "repository": repo})
        if not isinstance(repo_checkpoints[repo], dict):
            findings.append({"severity": "error", "code": "invalid_repository_checkpoint", "repository": repo})

    evidence_ids = {row.get("id") for row in evidence if isinstance(row.get("id"), str)}
    missing_refs = []
    for row in changes + milestones:
        refs = row.get("evidence_ids", [])
        if not isinstance(refs, list):
            findings.append({"severity": "error", "code": "invalid_evidence_reference_list"})
            continue
        for evidence_id in refs:
            if not isinstance(evidence_id, str) or evidence_id not in evidence_ids:
                missing_refs.append(str(evidence_id))
    if missing_refs:
        findings.append({"severity": "error", "code": "missing_evidence_references", "count": len(missing_refs), "examples": sorted(set(missing_refs))[:10]})

    report = read_json(state / "operations" / "last_ingestion_run.json", {})
    if report:
        if not isinstance(report, dict) or report.get("status") not in ("success", "failed"):
            findings.append({"severity": "error", "code": "invalid_last_run_status"})
        else:
            finished = report.get("finished_at") or report.get("started_at")
            try:
                timestamp = datetime.fromisoformat(finished.replace("Z", "+00:00"))
                current = now or datetime.now(timezone.utc)
                age_hours = (current - timestamp).total_seconds() / 3600
                if age_hours > stale_after_hours:
                    findings.append({"severity": "warning", "code": "stale_ingestion_run", "age_hours": round(age_hours, 2)})
            except (AttributeError, ValueError):
                findings.append({"severity": "error", "code": "invalid_last_run_timestamp"})
    elif public:
        findings.append({"severity": "warning", "code": "missing_ingestion_run_report"})

    backup = {"checked": False}
    if backup_path:
        try:
            result = verify_backup(backup_path)
            backup = {"checked": True, "verified": True, "file_count": result["file_count"]}
        except Exception as exc:
            backup = {"checked": True, "verified": False}
            findings.append({"severity": "error", "code": "backup_verification_failed", "message": str(exc)[:300]})

    errors = sum(item["severity"] == "error" for item in findings)
    warnings = sum(item["severity"] == "warning" for item in findings)
    return {
        "schema_version": 1,
        "generated_at": (now or datetime.now(timezone.utc)).isoformat(),
        "status": "failed" if errors else ("warning" if warnings else "healthy"),
        "summary": {
            "public_repositories": len(public),
            "events": len(events),
            "unique_event_ids": len(seen),
            "evidence_records": len(evidence),
            "findings": len(findings),
            "errors": errors,
            "warnings": warnings,
        },
        "backup": backup,
        "findings": findings,
    }


def write_report_files(result, output_path, history_dir=None):
    """Atomically update the latest report and retain an immutable history copy."""
    output = Path(output_path)
    history = Path(history_dir) if history_dir else output.parent / "history"
    history.mkdir(parents=True, exist_ok=True)
    output.parent.mkdir(parents=True, exist_ok=True)

    payload = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode("utf-8")
    generated_at = datetime.fromisoformat(result["generated_at"].replace("Z", "+00:00"))
    stamp = generated_at.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    digest = hashlib.sha256(payload).hexdigest()[:12]
    history_path = history / f"integrity-{stamp}-{digest}.json"

    try:
        with history_path.open("xb") as archived:
            archived.write(payload)
            archived.flush()
            os.fsync(archived.fileno())
    except FileExistsError:
        if history_path.read_bytes() != payload:
            raise RuntimeError(f"Integrity history collision at {history_path}")

    with tempfile.NamedTemporaryFile(
        mode="wb", dir=output.parent, prefix=f".{output.name}.", suffix=".tmp", delete=False
    ) as temporary:
        temporary.write(payload)
        temporary.flush()
        os.fsync(temporary.fileno())
        temporary_path = Path(temporary.name)
    os.replace(temporary_path, output)
    return {"latest": str(output), "history": str(history_path)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", default="data/ingestion")
    parser.add_argument("--repository-config", default="config/repositories.json")
    parser.add_argument("--backup")
    parser.add_argument("--output", default="data/ingestion/operations/integrity_report.json")
    parser.add_argument("--history-dir")
    parser.add_argument("--stale-after-hours", type=int, default=48)
    args = parser.parse_args()
    result = audit(args.state_dir, args.repository_config, args.backup, stale_after_hours=args.stale_after_hours)
    paths = write_report_files(result, args.output, args.history_dir)
    print(json.dumps({"status": result["status"], "summary": result["summary"], **paths}, indent=2))
    if result["status"] == "failed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()

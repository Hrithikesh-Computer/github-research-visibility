#!/usr/bin/env python3
"""Build a read-only static dashboard from configured public engineering records.

The module is intentionally organized as small transformation stages:
load public inputs, filter evidence, prepare content/media approvals, build
operational summaries, and finally write the static dashboard payload.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent

SAFE_INTEGRITY_CODES = {
    "invalid_event_id",
    "duplicate_event_ids",
    "event_outside_public_allowlist",
    "checkpoint_outside_public_allowlist",
    "invalid_repository_checkpoint",
    "invalid_evidence_reference_list",
    "missing_evidence_references",
    "invalid_last_run_status",
    "stale_ingestion_run",
    "invalid_last_run_timestamp",
    "missing_ingestion_run_report",
    "backup_verification_failed",
}

SAFE_INTEGRITY_FINDING_FIELDS = {
    "severity",
    "code",
    "count",
    "examples",
    "age_hours",
    "repository",
}


def read_json(path: str | Path, default=None):
    """Read an optional JSON document, returning default when it is absent."""
    path = Path(path)
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: str | Path) -> list[dict]:
    """Read JSON Lines and fail closed on malformed or non-object records."""
    path = Path(path)
    if not path.exists():
        return []

    rows = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Malformed JSONL {path}:{line_number}") from exc
        if not isinstance(row, dict):
            raise RuntimeError(f"Expected object {path}:{line_number}")
        rows.append(row)
    return rows


# Backwards-compatible alias used by older callers and tests.
def readj(path, default=None):
    return read_json(path, default)


def readl(path):
    return read_jsonl(path)


def valid_url(value: object) -> bool:
    """Accept only absolute HTTP(S) evidence URLs."""
    parsed = urlparse(str(value or ""))
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def validurl(value: object) -> bool:
    """Backwards-compatible alias."""
    return valid_url(value)


def load_public_registry(registry_path: str | Path) -> dict[str, dict]:
    """Return enabled public repositories from the versioned registry."""
    config = read_json(registry_path)
    if not isinstance(config, dict) or config.get("schema_version") != 1:
        raise RuntimeError("Unsupported repository registry")

    return {
        item["full_name"]: item
        for item in config.get("repositories", [])
        if isinstance(item, dict)
        and item.get("enabled", True)
        and item.get("visibility", "public") == "public"
        and item.get("full_name")
    }


def load_core_records(state: Path, public: dict[str, dict]) -> dict:
    """Load and filter public projects, changes, events, evidence and topics."""
    projects = [
        row for row in read_jsonl(state / "knowledge_projects.jsonl")
        if row.get("repository") in public
    ]
    projects_by_repository = {row["repository"]: row for row in projects}
    projects_by_id = {row["project_id"]: row for row in projects}

    changes = [
        row for row in read_jsonl(state / "engineering_changes.jsonl")
        if row.get("repository", {}).get("visibility") == "public"
        and row.get("repository", {}).get("full_name") in public
    ]
    changes.sort(key=lambda row: row.get("observed_at", ""), reverse=True)
    change_ids = {row.get("id") for row in changes}

    events = [
        row for row in read_jsonl(state / "events.jsonl")
        if row.get("repository") in public and valid_url(row.get("source_url"))
    ]
    events.sort(key=lambda row: row.get("observed_at", ""), reverse=True)

    milestones = [
        row for row in read_jsonl(state / "milestones.jsonl")
        if row.get("repository") in public
    ]

    evidence_ids = {
        evidence_id
        for row in changes + milestones
        for evidence_id in row.get("evidence_ids", [])
    }
    for event in events:
        event_key = str(event.get("event_id", "")) + "|event"
        evidence_ids.add(
            "evidence-" + hashlib.sha256(event_key.encode()).hexdigest()[:32]
        )

    evidence = [
        row for row in read_jsonl(state / "evidence.jsonl")
        if row.get("id") in evidence_ids and valid_url(row.get("source_url"))
    ]
    evidence_ids = {row.get("id") for row in evidence}

    topics = read_jsonl(state / "knowledge_topics.jsonl")
    links = [
        row for row in read_jsonl(state / "knowledge_links.jsonl")
        if set(row.get("evidence_ids", [])).issubset(evidence_ids)
    ]
    decisions = [
        row for row in read_jsonl(state / "decision_candidates.jsonl")
        if row.get("project_id") in projects_by_id
        and set(row.get("evidence_ids", [])).issubset(evidence_ids)
    ]
    patterns = [
        row for row in read_jsonl(state / "pattern_candidates.jsonl")
        if set(row.get("repositories", [])).issubset(set(public))
    ]
    questions = [
        row for row in read_jsonl(state / "open_questions.jsonl")
        if row.get("project_id") in projects_by_id
        and set(row.get("evidence_ids", [])).issubset(evidence_ids)
    ]

    portfolio = read_json(state / "portfolio" / "portfolio_snapshot.json", {}) or {}
    portfolio["projects"] = [
        row for row in portfolio.get("projects", [])
        if row.get("repository") in public
    ]
    portfolio["milestones"] = [
        row for row in portfolio.get("milestones", [])
        if set(row.get("evidence_ids", [])).issubset(evidence_ids)
    ]
    portfolio["research_topics"] = [
        row for row in portfolio.get("research_topics", [])
        if set(row.get("related_project_ids", [])).intersection(projects_by_id)
    ]

    return {
        "projects": projects,
        "projects_by_repository": projects_by_repository,
        "projects_by_id": projects_by_id,
        "changes": changes,
        "change_ids": change_ids,
        "events": events,
        "milestones": milestones,
        "evidence": evidence,
        "evidence_ids": evidence_ids,
        "topics": topics,
        "links": links,
        "decisions": decisions,
        "patterns": patterns,
        "questions": questions,
        "portfolio": portfolio,
    }


def load_content_assets(
    state: Path,
    change_ids: set[str],
    evidence_ids: set[str],
) -> dict:
    """Load public content assets only when source changes and evidence remain valid."""
    content_dir = state / "content"
    assets = []
    for asset in read_jsonl(content_dir / "content_assets.jsonl"):
        source_ids = asset.get("source_change_ids") or []
        if not source_ids or not set(source_ids).issubset(change_ids):
            continue

        relative_path = str(asset.get("body_file", ""))
        if not relative_path.startswith("assets/"):
            continue
        body_path = content_dir / relative_path
        if not body_path.is_file():
            continue

        body = body_path.read_text(encoding="utf-8")
        if hashlib.sha256(body.encode()).hexdigest() != asset.get("body_sha256"):
            continue
        if not set(asset.get("evidence_ids", [])).issubset(evidence_ids):
            continue

        public_asset = dict(asset)
        public_asset["body_markdown"] = body[:120000]
        assets.append(public_asset)

    asset_ids = {asset["asset_id"] for asset in assets}
    claims = [
        row for row in read_jsonl(content_dir / "content_claims.jsonl")
        if row.get("asset_id") in asset_ids
        and set(row.get("evidence_ids", [])).issubset(evidence_ids)
    ]
    approvals = [
        row for row in read_jsonl(content_dir / "content_approvals.jsonl")
        if row.get("asset_id") in asset_ids
    ]
    approval_events = [
        row for row in read_jsonl(content_dir / "approval_events.jsonl")
        if row.get("asset_id") in asset_ids
    ]

    for asset in assets:
        decision = next(
            (
                row for row in approvals
                if row.get("asset_id") == asset["asset_id"]
                and row.get("asset_revision") == asset.get("asset_revision")
            ),
            {},
        )
        asset["approval_state"] = decision.get("state", "draft")
        asset["approval_reviewer"] = decision.get("reviewer")

    return {
        "directory": content_dir,
        "assets": assets,
        "asset_ids": asset_ids,
        "claims": claims,
        "approvals": approvals,
        "approval_events": approval_events,
    }


def load_media_assets(
    state: Path,
    output: Path,
    content_assets: list[dict],
    content_asset_ids: set[str],
    evidence_ids: set[str],
) -> dict:
    """Filter media by current approved-source evidence and copy safe files."""
    media_dir = state / "media"
    media = [
        row for row in read_jsonl(media_dir / "media_manifest.jsonl")
        if row.get("source_content_asset_id") in content_asset_ids
        and set(row.get("evidence_ids", [])).issubset(evidence_ids)
    ]
    media_ids = {row.get("media_id") for row in media}
    approvals = [
        row for row in read_jsonl(media_dir / "media_approvals.jsonl")
        if row.get("media_id") in media_ids
    ]
    approval_events = [
        row for row in read_jsonl(media_dir / "approval_events.jsonl")
        if row.get("asset_id") in media_ids
    ]
    content_by_id = {row.get("asset_id"): row for row in content_assets}

    for asset in media:
        decision = next(
            (
                row for row in approvals
                if row.get("media_id") == asset.get("media_id")
            ),
            {},
        )
        current_content = content_by_id.get(asset.get("source_content_asset_id"))
        stale_reasons = []
        if current_content is None:
            stale_reasons.append("source_content_missing")
        else:
            if current_content.get("asset_revision") != asset.get("source_content_revision"):
                stale_reasons.append("source_content_revision_changed")
            if sorted(current_content.get("evidence_ids", [])) != sorted(
                asset.get("evidence_ids", [])
            ):
                stale_reasons.append("source_evidence_set_changed")

        raw_state = decision.get("state", "draft")
        asset["approval_state"] = raw_state
        asset["approval_reviewer"] = decision.get("reviewer")
        asset["stale_reasons"] = stale_reasons
        asset["effective_review_state"] = (
            "stale" if stale_reasons and raw_state == "approved"
            else "blocked" if stale_reasons
            else raw_state
        )

        safe_files = {}
        for field, relative_path in asset.get("files", {}).items():
            parts = Path(str(relative_path)).parts
            if (
                len(parts) != 3
                or parts[0] != "files"
                or parts[1] != asset.get("media_id")
                or any(part in ("..", ".") for part in parts)
            ):
                continue

            source = media_dir.joinpath(*parts)
            if not source.is_file() or source.is_symlink():
                continue

            target = output / "media" / asset["media_id"] / source.name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            safe_files[field] = (
                "media/" + asset["media_id"] + "/" + source.name
            )
        asset["dashboard_files"] = safe_files

    return {
        "assets": media,
        "asset_ids": media_ids,
        "approvals": approvals,
        "approval_events": approval_events,
    }


def build_project_summaries(
    public: dict[str, dict],
    projects_by_repository: dict[str, dict],
    changes: list[dict],
    milestones: list[dict],
    links: list[dict],
    topics: list[dict],
) -> tuple[list[dict], dict[str, int]]:
    """Build per-repository summaries and category counts from public records."""
    summaries = []
    for repository, registry_entry in public.items():
        project = projects_by_repository.get(repository, {})
        project_id = project.get("project_id")
        project_changes = [
            row for row in changes
            if row["repository"]["full_name"] == repository
        ]
        project_milestones = [
            row for row in milestones
            if row.get("repository") == repository
        ]
        topic_ids = {
            row.get("target_id")
            for row in links
            if row.get("relation") == "associated_with"
            and row.get("source_id") == project_id
        }
        summaries.append(
            {
                "project_id": project_id or repository,
                "name": project.get("name") or repository.split("/")[-1],
                "repository": repository,
                "description": (
                    project.get("description")
                    or registry_entry.get("purpose", "")
                ),
                "change_count": len(project_changes),
                "milestone_count": len(project_milestones),
                "evidence_count": len(
                    {
                        evidence_id
                        for row in project_changes
                        for evidence_id in row.get("evidence_ids", [])
                    }
                ),
                "latest_change_at": max(
                    [row.get("observed_at", "") for row in project_changes],
                    default=None,
                ),
                "research_topics": [
                    row.get("name")
                    for row in topics
                    if row.get("topic_id") in topic_ids
                ],
                "source_url": "https://github.com/" + repository,
            }
        )

    categories: dict[str, int] = {}
    for row in changes:
        category = row.get("category", "other")
        categories[category] = categories.get(category, 0) + 1
    return summaries, categories


def load_integrity_report(state: Path) -> dict:
    """Expose only the small, allowlisted integrity summary."""
    report = read_json(state / "operations" / "integrity_report.json", {}) or {}
    if report and not isinstance(report, dict):
        raise RuntimeError("Invalid ingestion integrity report")
    if report.get("status") not in (None, "healthy", "warning", "failed"):
        raise RuntimeError("Invalid ingestion integrity status")

    safe_report = {
        key: value
        for key, value in report.items()
        if key in {"schema_version", "generated_at", "status", "summary", "backup", "findings"}
    }
    safe_report["findings"] = [
        {
            key: value
            for key, value in finding.items()
            if key in SAFE_INTEGRITY_FINDING_FIELDS
        }
        for finding in report.get("findings", [])
        if finding.get("severity") in ("error", "warning")
        and finding.get("code") in SAFE_INTEGRITY_CODES
    ]
    return safe_report


def load_ingestion_report(state: Path, public: dict[str, dict]) -> dict:
    """Expose current and historical ingestion results for configured public repos."""
    operations_dir = state / "operations"
    report = read_json(operations_dir / "last_ingestion_run.json", {}) or {}
    if report and not isinstance(report, dict):
        raise RuntimeError("Invalid ingestion run report")
    if report.get("status") not in (None, "success", "failed"):
        raise RuntimeError("Invalid ingestion run status")

    safe_report = {
        key: value
        for key, value in report.items()
        if key in {
            "schema_version",
            "run_id",
            "status",
            "started_at",
            "finished_at",
            "repositories_scanned",
            "new_events",
            "checkpoint_committed",
            "event_log_committed",
            "repositories",
        }
    }
    safe_report["repositories"] = [
        {
            "repository": row.get("repository"),
            "status": row.get("status"),
            "events_observed": row.get("events_observed", 0),
            "new_events": row.get("new_events", 0),
            "commit_scan_truncated": bool(row.get("commit_scan_truncated")),
            "activity_scan_truncated": row.get("activity_scan_truncated", {}),
        }
        for row in report.get("repositories", [])
        if row.get("repository") in public
    ]

    history = []
    for row in read_jsonl(operations_dir / "ingestion_runs.jsonl"):
        if not isinstance(row, dict) or row.get("status") not in ("success", "failed"):
            continue
        safe_rows = []
        for item in row.get("repositories", []):
            if not isinstance(item, dict) or item.get("repository") not in public:
                continue
            safe_rows.append(
                {
                    "repository": item.get("repository"),
                    "status": item.get("status"),
                    "events_observed": item.get("events_observed", 0),
                    "new_events": item.get("new_events", 0),
                    "commit_scan_truncated": bool(item.get("commit_scan_truncated")),
                    "activity_scan_truncated": {
                        key: bool(value)
                        for key, value in (item.get("activity_scan_truncated") or {}).items()
                        if key in ("issues", "pull_requests", "releases")
                    },
                    "error_type": item.get("error_type"),
                }
            )

        # Do not expose a run that contains no configured public repositories.
        if not safe_rows:
            continue
        history.append(
            {
                "run_id": row.get("run_id"),
                "status": row.get("status"),
                "started_at": row.get("started_at"),
                "finished_at": row.get("finished_at"),
                "repositories_scanned": len(safe_rows),
                "new_events": sum(item.get("new_events", 0) for item in safe_rows),
                "checkpoint_committed": bool(row.get("checkpoint_committed")),
                "event_log_committed": bool(row.get("event_log_committed")),
                "repositories": safe_rows,
            }
        )

    history.sort(
        key=lambda row: row.get("finished_at") or row.get("started_at") or "",
        reverse=True,
    )
    safe_report["history"] = history[:100]
    return safe_report


def build_operational_timeline(
    ingestion_report: dict,
    integrity_report: dict,
    state: Path,
    assets: list[dict],
    media_assets: list[dict],
    content_approval_events: list[dict],
    media_approval_events: list[dict],
) -> tuple[list[dict], dict[str, int]]:
    """Aggregate safe ingestion, integrity, recovery and approval events."""
    timeline = []
    for row in ingestion_report.get("history", []):
        timeline.append(
            {
                "type": "ingestion",
                "occurred_at": row.get("finished_at") or row.get("started_at"),
                "status": row.get("status"),
                "title": "Repository ingestion run",
                "summary": (
                    str(row.get("repositories_scanned", 0))
                    + " repositories · "
                    + str(row.get("new_events", 0))
                    + " new events"
                ),
                "run_id": row.get("run_id"),
            }
        )

    operations_dir = state / "operations"
    integrity_history_dir = operations_dir / "integrity-history"
    integrity_files = (
        sorted(integrity_history_dir.glob("integrity-*.json"))
        if integrity_history_dir.exists()
        else []
    )
    if not integrity_files and integrity_report.get("generated_at"):
        # The latest report may be the only retained report on a fresh install.
        integrity_files = [None]

    for report_file in integrity_files[-100:]:
        report = (
            integrity_report if report_file is None else read_json(report_file, {})
        ) or {}
        if not isinstance(report, dict) or report.get("status") not in (
            "healthy",
            "warning",
            "failed",
        ):
            continue
        summary = report.get("summary") or {}
        timeline.append(
            {
                "type": "integrity",
                "occurred_at": report.get("generated_at"),
                "status": report.get("status"),
                "title": "Ingestion integrity audit",
                "summary": (
                    str(summary.get("errors", 0))
                    + " errors · "
                    + str(summary.get("warnings", 0))
                    + " warnings"
                ),
                "findings": [
                    {
                        "severity": finding.get("severity"),
                        "code": finding.get("code"),
                        "count": finding.get("count", 1),
                    }
                    for finding in report.get("findings", [])
                    if finding.get("code") in SAFE_INTEGRITY_CODES
                    and finding.get("severity") in ("error", "warning")
                ],
            }
        )

    recovery_report = read_json(operations_dir / "recovery_drill.json", {}) or {}
    if isinstance(recovery_report, dict) and recovery_report.get("status") in (
        "passed",
        "failed",
    ):
        timeline.append(
            {
                "type": "recovery",
                "occurred_at": recovery_report.get("completed_at"),
                "status": recovery_report.get("status"),
                "title": "Backup and restore drill",
                "summary": (
                    str(recovery_report.get("restored_file_count", 0))
                    + " files restored · hash match "
                    + str(bool(recovery_report.get("file_hashes_match")))
                ),
                "backup_verified": bool(recovery_report.get("backup_verified")),
                "integrity_status": recovery_report.get("restored_integrity_status"),
            }
        )

    content_titles = {
        asset.get("asset_id"): asset.get("title") or asset.get("asset_id")
        for asset in assets
    }
    media_titles = {
        asset.get("media_id"): asset.get("source_content_asset_id") or asset.get("media_id")
        for asset in media_assets
    }

    for event in content_approval_events + media_approval_events:
        asset_kind = event.get("asset_kind")
        asset_id = event.get("asset_id")
        allowed_ids = (
            {asset.get("asset_id") for asset in assets}
            if asset_kind == "content"
            else {asset.get("media_id") for asset in media_assets}
            if asset_kind == "media"
            else set()
        )
        if asset_id not in allowed_ids:
            continue

        timeline.append(
            {
                "type": "approval",
                "occurred_at": event.get("occurred_at"),
                "status": event.get("to_state"),
                "title": (
                    "Content approval decision"
                    if asset_kind == "content"
                    else "Media approval decision"
                ),
                "summary": (
                    str(event.get("action", "decision"))
                    + " · "
                    + str(event.get("from_state", ""))
                    + " → "
                    + str(event.get("to_state", ""))
                ),
                "asset_id": asset_id,
                "asset_title": (
                    content_titles.get(asset_id)
                    if asset_kind == "content"
                    else media_titles.get(asset_id)
                ),
                "actor": event.get("reviewer"),
                "asset_kind": asset_kind,
            }
        )

    timeline.sort(key=lambda row: row.get("occurred_at") or "", reverse=True)
    timeline = timeline[:500]
    summary = {
        kind: sum(1 for row in timeline if row.get("type") == kind)
        for kind in ("ingestion", "integrity", "recovery", "approval")
    }
    return timeline, summary


def build(
    registry,
    state,
    out,
    repo="Hrithikesh-Computer/github-research-visibility",
):
    """Build the dashboard payload and copy its static frontend to the output."""
    state = Path(state)
    output = Path(out)
    public = load_public_registry(registry)
    core = load_core_records(state, public)

    content = load_content_assets(
        state,
        core["change_ids"],
        core["evidence_ids"],
    )
    media = load_media_assets(
        state,
        output,
        content["assets"],
        content["asset_ids"],
        core["evidence_ids"],
    )

    project_summaries, categories = build_project_summaries(
        public,
        core["projects_by_repository"],
        core["changes"],
        core["milestones"],
        core["links"],
        core["topics"],
    )
    integrity_report = load_integrity_report(state)
    ingestion_report = load_ingestion_report(state, public)
    operational_timeline, operational_summary = build_operational_timeline(
        ingestion_report,
        integrity_report,
        state,
        content["assets"],
        media["assets"],
        content["approval_events"],
        media["approval_events"],
    )

    generated_at = (
        dt.datetime.now(dt.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )
    portfolio_summary = read_json(
        state / "portfolio" / "portfolio_summary.json", {}
    ) or {}
    data = {
        "schema_version": 1,
        "generated_at": generated_at,
        "platform_repository": repo,
        "approval_workflow_url": "https://github.com/" + repo + "/actions/workflows/human-approval.yml",
        "visibility_scope": (
            "Enabled public repositories only. Private repositories and "
            "unlinked records are excluded."
        ),
        "pipeline": {
            "repository_count": len(public),
            "project_count": len(project_summaries),
            "event_count": len(core["events"]),
            "engineering_change_count": len(core["changes"]),
            "evidence_count": len(core["evidence"]),
            "research_topic_count": len(core["topics"]),
            "milestone_count": len(core["milestones"]),
            "content_asset_count": len(content["assets"]),
            "media_asset_count": len(media["assets"]),
            "pending_content_approvals": sum(
                asset["approval_state"] in ("draft", "in_review")
                for asset in content["assets"]
            ),
            "pending_media_approvals": sum(
                asset["approval_state"] in ("draft", "in_review")
                for asset in media["assets"]
            ),
            "category_counts": categories,
            "latest_source_observation": max(
                [
                    row.get("observed_at", "")
                    for row in core["changes"] + core["events"]
                ],
                default=None,
            ),
            "external_publish_actions": False,
        },
        "projects": project_summaries,
        "changes": core["changes"][:300],
        "events": core["events"][:300],
        "evidence": core["evidence"][:1000],
        "research_topics": core["topics"],
        "knowledge_links": core["links"],
        "milestones": core["milestones"][:500],
        "decision_candidates": core["decisions"],
        "pattern_candidates": core["patterns"],
        "open_questions": core["questions"],
        "portfolio": core["portfolio"],
        "content_assets": content["assets"][:100],
        "content_claims": content["claims"],
        "content_approvals": content["approvals"],
        "media_assets": media["assets"],
        "media_approvals": media["approvals"],
        "approval_events": (
            content["approval_events"] + media["approval_events"]
        )[:500],
        "source_summaries": [
            read_json(state / "knowledge_summary.json", {}),
            portfolio_summary,
            read_json(state / "content" / "content_summary.json", {}),
            read_json(state / "media" / "media_summary.json", {}),
        ],
        "ingestion_health": ingestion_report,
        "integrity": integrity_report,
        "operational_timeline": operational_timeline,
        "operational_summary": operational_summary,
    }

    output.mkdir(parents=True, exist_ok=True)
    for filename in ("index.html", "app.js", "styles.css", "README.md"):
        shutil.copy2(ROOT / filename, output / filename)

    temporary = output / "data.json.tmp"
    temporary.write_text(
        json.dumps(data, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary.replace(output / "data.json")
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repository-config",
        default="config/repositories.json",
    )
    parser.add_argument("--state-dir", default="data/ingestion")
    parser.add_argument("--output-dir", default="dashboard-site")
    parser.add_argument(
        "--platform-repo",
        default="Hrithikesh-Computer/github-research-visibility",
    )
    args = parser.parse_args()

    data = build(
        args.repository_config,
        args.state_dir,
        args.output_dir,
        args.platform_repo,
    )
    print(
        json.dumps(
            {
                "repositories": data["pipeline"]["repository_count"],
                "changes": data["pipeline"]["engineering_change_count"],
                "evidence": data["pipeline"]["evidence_count"],
                "content": data["pipeline"]["content_asset_count"],
                "media": data["pipeline"]["media_asset_count"],
                "private_sources_included": False,
                "publishing": False,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

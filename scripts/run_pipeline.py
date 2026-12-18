#!/usr/bin/env python3
"""Run the deterministic evidence-to-dashboard pipeline; never publish externally."""
from __future__ import annotations
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(ROOT / "dashboard"))

from analyze_engineering_changes import run_analysis
from build_engineering_knowledge import build_knowledge
from build_living_portfolio import build_portfolio
from generate_evidence_content import build as build_content
from build_dashboard import build as build_dashboard
from audit_media_review import audit_media


def read_jsonl(path):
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
            raise RuntimeError(f"Malformed JSONL at {path}:{line_number}") from exc
        if not isinstance(row, dict):
            raise RuntimeError(f"Expected JSON object at {path}:{line_number}")
        rows.append(row)
    return rows


def validate_pipeline_contract(state_dir):
    """Fail closed on broken evidence lineage or approvals for obsolete revisions."""
    state = Path(state_dir)
    evidence = read_jsonl(state / "evidence.jsonl")
    evidence_ids = {row.get("id") for row in evidence if row.get("id")}
    changes = read_jsonl(state / "engineering_changes.jsonl")
    change_ids = {row.get("id") for row in changes if row.get("id")}
    links = read_jsonl(state / "knowledge_links.jsonl")
    for change in changes:
        missing = set(change.get("evidence_ids", [])) - evidence_ids
        if missing:
            raise RuntimeError(f"Engineering change {change.get('id')} has orphan evidence: {sorted(missing)}")
    for link in links:
        missing = set(link.get("evidence_ids", [])) - evidence_ids
        if missing:
            raise RuntimeError(f"Knowledge link {link.get('link_id')} has orphan evidence: {sorted(missing)}")

    content_dir = state / "content"
    assets = read_jsonl(content_dir / "content_assets.jsonl")
    claims = read_jsonl(content_dir / "content_claims.jsonl")
    approvals = read_jsonl(content_dir / "content_approvals.jsonl")
    asset_by_id = {row.get("asset_id"): row for row in assets}
    for asset in assets:
        missing = set(asset.get("evidence_ids", [])) - evidence_ids
        if missing:
            raise RuntimeError(f"Content asset {asset.get('asset_id')} has orphan evidence: {sorted(missing)}")
        missing_changes = set(asset.get("source_change_ids", [])) - change_ids
        if missing_changes:
            raise RuntimeError(f"Content asset {asset.get('asset_id')} has unknown source changes: {sorted(missing_changes)}")
    for claim in claims:
        if claim.get("asset_id") not in asset_by_id:
            raise RuntimeError(f"Claim {claim.get('claim_id')} references an unknown content asset")
        missing = set(claim.get("evidence_ids", [])) - evidence_ids
        if missing:
            raise RuntimeError(f"Claim {claim.get('claim_id')} has orphan evidence: {sorted(missing)}")
    current_revisions = {row.get("asset_id"): row.get("asset_revision") for row in assets}
    for approval in approvals:
        asset_id = approval.get("asset_id")
        current_revision = current_revisions.get(asset_id)
        if approval.get("state") == "approved" and current_revision is not None:
            if approval.get("asset_revision") != current_revision:
                raise RuntimeError(f"Approved content {asset_id} does not match its current revision")
    return {
        "evidence_records": len(evidence),
        "engineering_changes": len(changes),
        "knowledge_links": len(links),
        "content_assets": len(assets),
        "content_claims": len(claims),
        "content_approvals": len(approvals),
        "external_publishing": False,
        "private_sources_included": False,
    }


def run_pipeline(repository_config, knowledge_config, portfolio_config,
                 content_config, state_dir, dashboard_dir, max_events=20):
    state = Path(state_dir)
    state.mkdir(parents=True, exist_ok=True)
    analysis = run_analysis(repository_config, state, max_events=max_events)
    _, knowledge = build_knowledge(knowledge_config, state, state)
    portfolio, _ = build_portfolio(
        portfolio_config, repository_config, state, state, state / "portfolio"
    )
    assets, claims, approvals, content = build_content(
        content_config, repository_config, state, state, state / "content"
    )
    media_review = audit_media(state)
    dashboard = build_dashboard(repository_config, state, dashboard_dir)
    contract = validate_pipeline_contract(state)
    summary = {
        "schema_version": 1,
        "analysis": analysis,
        "knowledge": knowledge,
        "portfolio": {
            "snapshot_id": portfolio.get("snapshot_id"),
            "status": portfolio.get("status"),
        },
        "content": content,
        "media_review": {
            "assets": len(media_review),
            "stale_approvals": sum(x["effective_review_state"] == "stale" for x in media_review),
            "blocked_assets": sum(x["effective_review_state"] == "blocked" for x in media_review),
        },
        "dashboard": {
            "projects": len(dashboard.get("projects", [])),
            "content_assets": len(dashboard.get("content_assets", [])),
        },
        "contract": contract,
        "approval_required_before_external_use": True,
        "external_publishing": False,
        "media_generation": "separate approval-gated stage",
    }
    target = state / "pipeline_summary.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(target)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository-config", default="config/repositories.json")
    parser.add_argument("--knowledge-config", default="config/knowledge_map.json")
    parser.add_argument("--portfolio-config", default="config/portfolio.json")
    parser.add_argument("--content-config", default="config/content.json")
    parser.add_argument("--state-dir", default=os.environ.get("INGESTION_STATE_DIR", "data/ingestion"))
    parser.add_argument("--dashboard-dir", default="dashboard-site")
    parser.add_argument("--max-events", type=int, default=20)
    args = parser.parse_args()
    result = run_pipeline(
        args.repository_config, args.knowledge_config, args.portfolio_config,
        args.content_config, args.state_dir, args.dashboard_dir, args.max_events
    )
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

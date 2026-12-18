#!/usr/bin/env python3
"""Produce a machine-readable, fail-closed operational readiness report."""
from __future__ import annotations
import argparse, json, os, sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_FILES = [
    "scripts/run_pipeline.py", "scripts/ingest_github_events.py", "scripts/audit_media_review.py",
    "scripts/persist_media_files.py", "scripts/backup_ingestion_state.py",
    "scripts/collect_operational_metrics.py", "dashboard/build_dashboard.py",
    "dashboard/app.js", "dashboard/index.html",
    ".github/workflows/persistent-ingestion.yml",
    ".github/workflows/end-to-end-pipeline.yml",
    ".github/workflows/media-production.yml",
    ".github/workflows/production-readiness.yml",
    "tests/test_persistent_ingestion_contract.py",
    "tests/test_pipeline_contracts.py",
    "tests/test_media_review_integration.py",
]
CONFIGS = ["repositories.json", "knowledge_map.json", "portfolio.json", "content.json", "media.json"]

def check(name, status, detail, severity="warning"):
    return {"name": name, "status": status, "detail": detail, "severity": severity}

def build_report(root=ROOT, state_dir=None, environ=None):
    root = Path(root)
    env = os.environ if environ is None else environ
    checks = []
    missing = [p for p in REQUIRED_FILES if not (root / p).is_file()]
    checks.append(check("required_files", "fail" if missing else "pass",
                        "Missing: " + ", ".join(missing) if missing else "All required pipeline files exist.",
                        "critical"))

    configs = {}
    config_errors = []
    for name in CONFIGS:
        path = root / "config" / name
        try:
            configs[name] = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            config_errors.append(f"{name}: {exc}")
    checks.append(check("configuration_json", "fail" if config_errors else "pass",
                        "; ".join(config_errors) if config_errors else "All four configuration files parse.",
                        "critical"))

    registry = configs.get("repositories.json", {})
    repos = registry.get("repositories", [])
    private_enabled = [r.get("full_name") for r in repos
                       if r.get("visibility") == "private" and r.get("enabled")]
    private_flag = registry.get("private_repository_ingestion", {}).get("enabled", False)
    portfolio = configs.get("portfolio.json", {}).get("visibility", {})
    content = configs.get("content.json", {}).get("editorial_policy", {})
    safe = not private_enabled and not private_flag and portfolio.get("allow_private_sources") is False and portfolio.get("publish_directly") is False and content.get("private_sources_allowed") is False and content.get("direct_publish") is False
    checks.append(check("privacy_and_publish_guards", "pass" if safe else "fail",
                        "Private ingestion and direct publishing are disabled." if safe else "A private-ingestion or direct-publishing guard is enabled or missing.",
                        "critical"))

    scripts = list((root / "scripts").glob("*.py"))
    syntax_errors = []
    for path in scripts:
        try:
            compile(path.read_text(encoding="utf-8"), str(path), "exec")
        except (OSError, SyntaxError) as exc:
            syntax_errors.append(f"{path.relative_to(root)}: {exc}")
    checks.append(check("python_syntax", "fail" if syntax_errors else "pass",
                        "; ".join(syntax_errors) if syntax_errors else f"{len(scripts)} Python scripts compile.",
                        "critical"))

    state = Path(state_dir) if state_dir else root / "data" / "ingestion"
    state_file = state / "state.json"
    events_file = state / "events.jsonl"
    state_status = "not_configured"
    state_detail = "No restored ingestion state directory; bootstrap or restore is still required."
    if state.is_dir() and state_file.is_file():
        try:
            saved_state = json.loads(state_file.read_text(encoding="utf-8"))
            if saved_state.get("schema_version") != 1 or not isinstance(saved_state.get("repositories"), dict):
                raise ValueError("state.json must contain schema_version=1 and a repositories object")
            if events_file.exists():
                for line_number, line in enumerate(events_file.read_text(encoding="utf-8").splitlines(), 1):
                    if line.strip() and not isinstance(json.loads(line), dict):
                        raise ValueError(f"events.jsonl line {line_number} is not an object")
            state_status = "pass"
            state_detail = f"Valid ingestion checkpoint and event log found under {state}."
        except (OSError, json.JSONDecodeError, ValueError, AttributeError) as exc:
            state_status = "fail"
            state_detail = f"Invalid persisted ingestion state: {exc}"
    elif state.exists():
        state_detail = "State directory exists but has no state.json checkpoint; bootstrap or restore is still required."
    checks.append(check("persistent_state", state_status, state_detail, "critical" if state_status == "fail" else "warning"))

    token_present = bool(env.get("GITHUB_TOKEN"))
    checks.append(check("github_token", "pass" if token_present else "not_configured",
                        "GitHub token is present (value not inspected)." if token_present else "GITHUB_TOKEN is not present in this process environment."))

    media_config = configs.get("media.json", {})
    media_provider = media_config.get("provider", "tts_ai")
    media_policy = media_config.get("publishing", {})
    media_safe = media_policy.get("direct_publish") is False and media_policy.get("social_scheduling") is False and media_policy.get("media_review_required") is True
    checks.append(check("media_safety_policy", "pass" if media_safe else "fail",
                        "Media remains draft-only and requires separate human review." if media_safe else "Media publishing or review policy is unsafe or missing.", "critical"))
    if media_provider == "tts_ai":
        checks.append(check("media_generation_credential", "not_required",
                            "TTS.ai anonymous free-tier mode does not require an API key; provider quotas still apply."))
    elif media_provider == "openai_realtime":
        media_key = bool(env.get("OPENAI_API_KEY"))
        checks.append(check("media_generation_credential", "pass" if media_key else "not_configured",
                            "OpenAI credential is present (value not inspected)." if media_key else "OPENAI_API_KEY is not present."))
    else:
        checks.append(check("media_generation_credential", "fail", f"Unsupported media provider: {media_provider}", "critical"))

    critical_failures = sum(x["status"] == "fail" and x["severity"] == "critical" for x in checks)
    warnings = sum(x["status"] != "pass" and x["severity"] != "critical" for x in checks)
    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "overall": "blocked" if critical_failures else ("ready_with_warnings" if warnings else "ready"),
        "summary": {"checks": len(checks), "critical_failures": critical_failures, "warnings": warnings},
        "external_publishing": False,
        "private_repository_ingestion": False,
        "checks": checks,
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--state-dir", type=Path)
    parser.add_argument("--output", type=Path, default=Path("artifacts/production-readiness.json"))
    args = parser.parse_args()
    report = build_report(args.root, args.state_dir)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 1 if report["overall"] == "blocked" else 0

if __name__ == "__main__":
    raise SystemExit(main())

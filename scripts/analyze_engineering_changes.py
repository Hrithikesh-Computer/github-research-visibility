#!/usr/bin/env python3
"""Convert persisted GitHub observations into evidence-linked engineering changes.

This stage is deterministic and read-only. It records what GitHub exposed and
adds explicitly heuristic classification; it does not claim code correctness,
test execution, production impact, or author intent.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import tempfile
import urllib.parse
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

import generate_visibility_report as github
from ingest_github_events import api_headers_for_repo

EVENT_EVIDENCE_TYPES = {
    "commit": "commit_message",
    "pull_request": "pull_request",
    "release": "release",
    "issue": "issue",
}
CLASSIFICATION_RULES = (
    ("security", r"\bsecurity\b|\bauth(?:entication|orization)?\b|\btoken\b|\bsecret\b|\bpermission\b|\bcredential\b|\bencrypt(?:ion)?\b|\binjection\b|\bcve\b|\bowasp\b"),
    ("reliability", r"\bretr(?:y|ies)\b|\btimeout\b|\bbackoff\b|\brate.?limit\b|\bcircuit.?breaker\b|\bresilien(?:ce|t)\b|\bfailover\b|\brollback\b|\brecovery\b|\bidempot(?:ent|ency)\b|\bdead.?letter\b"),
    ("correctness", r"\bbug\b|\bfix(?:es|ed)?\b|\bregression\b|\binvariant\b|\bvalidation\b|\bboundary\b|\bedge.?case\b|\bcorrectness\b|\balgorithm\b|\bassert(?:ion)?\b"),
    ("performance", r"\bperformance\b|\blatency\b|\bthroughput\b|\bbenchmark\b|\boptimi[sz]\w*\b|\bprofil(?:e|ing)\b|\bcache\b|\bmemory\b"),
    ("data", r"\bschema\b|\bmigration\b|\bdatabase\b|\bpostgres\b|\bmysql\b|\bdelta\b|\bjson\b|\bserialization\b|\bpersist(?:ence|ed)?\b|\bquery\b|\bindex(?:ing)?\b"),
    ("architecture", r"\barchitecture\b|\bagent\b|\borchestrat\w*\b|\bgraph\b|\bworkflow\b|\bcontract\b|\binterface\b|\bmodule\b|\bcomponent\b|\bdesign\b|\bstate machine\b"),
    ("developer_experience", r"\bci\b|\bcd\b|\bworkflow\b|\blint\b|\bformat(?:ting)?\b|\bdeveloper\b|\bbuild\b|\bdependency\b|\btooling\b|\btest infrastructure\b"),
)


def utc_now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def isoformat(value):
    if isinstance(value, str):
        return value
    return value.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schemas"


def load_schema(name):
    path = SCHEMA_DIR / name
    schema = json.loads(path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return schema


def validate_record(record, schema_name):
    schema = load_schema(schema_name)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errors = sorted(validator.iter_errors(record), key=lambda error: list(error.path))
    if errors:
        details = "; ".join(
            f"{'/'.join(str(part) for part in error.path) or '<root>'}: {error.message}"
            for error in errors[:5]
        )
        raise ValueError(f"{schema_name} validation failed: {details}")


def stable_id(prefix, *parts):
    raw = "|".join(str(part or "") for part in parts)
    return prefix + "-" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def valid_source_url(value, repository):
    candidate = value or f"https://github.com/{repository}"
    parsed = urllib.parse.urlparse(candidate)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Evidence source URL is not an absolute HTTP(S) URL: {candidate!r}")
    return candidate


def read_jsonl(path):
    path = Path(path)
    if not path.exists():
        return []
    records = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"Malformed JSONL at {path}:{line_number}") from exc
            if not isinstance(value, dict):
                raise RuntimeError(f"Expected JSON object at {path}:{line_number}")
            records.append(value)
    return records


def atomic_write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def append_jsonl_atomic(path, records, id_field="id"):
    """Append records atomically; stable IDs make repeated processing idempotent."""
    if not records:
        return 0
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    existing_ids = set()
    if path.exists():
        for record in read_jsonl(path):
            if record.get(id_field):
                existing_ids.add(record[id_field])
    new_records = []
    seen_ids = set(existing_ids)
    for record in records:
        record_id = record.get(id_field)
        if record_id and record_id not in seen_ids:
            new_records.append(record)
            seen_ids.add(record_id)
    if not new_records:
        return 0

    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as target:
            if path.exists():
                with path.open("rb") as source:
                    shutil.copyfileobj(source, target)
            for record in new_records:
                target.write(json.dumps(record, sort_keys=True).encode("utf-8") + b"\n")
            target.flush()
            os.fsync(target.fileno())
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
    return len(new_records)


def event_evidence(event):
    event_type = event.get("event_type")
    evidence_type = EVENT_EVIDENCE_TYPES.get(event_type)
    if not evidence_type:
        raise ValueError(f"Unsupported event type: {event_type}")
    repository = event["repository"]
    text = "\n".join(part for part in (event.get("title"), event.get("summary")) if part)
    excerpt = text[:1200]
    observed_at = event.get("observed_at") or isoformat(utc_now())
    record = {
        "schema_version": 1,
        "id": stable_id("evidence", event.get("event_id"), "event"),
        "evidence_type": evidence_type,
        "source_url": valid_source_url(event.get("source_url"), repository),
        "source_ref": "event:" + event["event_id"],
        "observed_at": observed_at,
        "excerpt": excerpt,
        "content_sha256": hashlib.sha256(excerpt.encode("utf-8")).hexdigest(),
        "verification_status": "observed",
        "supports_claim_ids": [],
        "collector_version": "github-event-ingestion-v1",
    }
    validate_record(record, "evidence_record.schema.json")
    return record


def file_evidence(event, file_record, observed_at):
    repository = event["repository"]
    path = file_record.get("filename") or "unknown-path"
    patch = (file_record.get("patch") or "")[:1800]
    excerpt = patch or (
        f"GitHub reported file {path} with status {file_record.get('status', 'unknown')}; "
        f"additions={file_record.get('additions', 0)}, "
        f"deletions={file_record.get('deletions', 0)}. No textual patch was returned."
    )
    source_ref = f"{event.get('source_id', '')}:{path}"
    record = {
        "schema_version": 1,
        "id": stable_id("evidence", event.get("event_id"), "file", path, excerpt),
        "evidence_type": "diff_excerpt" if patch else "other",
        "source_url": valid_source_url(event.get("source_url"), repository),
        "source_ref": source_ref,
        "observed_at": observed_at,
        "excerpt": excerpt,
        "content_sha256": hashlib.sha256(excerpt.encode("utf-8")).hexdigest(),
        "verification_status": "observed",
        "supports_claim_ids": [],
        "collector_version": "github-event-ingestion-v1",
    }
    validate_record(record, "evidence_record.schema.json")
    return record


def classify_change(title, paths):
    """Return an explainable routing category, never a quality or impact score."""
    title_text = title or ""
    path_text = " ".join(paths or [])
    combined = (title_text + " " + path_text).lower()
    matches = []
    for category, pattern in CLASSIFICATION_RULES:
        found = sorted(set(re.findall(pattern, combined, flags=re.I)))
        if found:
            matches.append((category, found))
    if matches:
        category, signals = matches[0]
        return category, ["matched:" + item for item in signals], "rule_based_v1"

    normalized_paths = [path.lower() for path in paths]
    if normalized_paths and all(
        path.endswith((".md", ".rst", ".txt")) or path.startswith(("docs/", ".github/"))
        for path in normalized_paths
    ):
        return "documentation", ["matched:documentation_paths"], "rule_based_v1"

    return "other", ["matched:no_specific_rule"], "rule_based_v1"


def _commit_files(repo, event, api_get):
    sha = event.get("source_id") or ""
    if not sha:
        return [], False
    path = f"/repos/{urllib.parse.quote(repo['full_name'], safe='/')}/commits/{urllib.parse.quote(sha)}"
    detail = api_get(repo, path)
    if not isinstance(detail, dict):
        return [], False
    raw_files = detail.get("files") or []
    result = [{
        "filename": item.get("filename", ""),
        "status": item.get("status", "modified"),
        "additions": item.get("additions", 0),
        "deletions": item.get("deletions", 0),
        "patch": item.get("patch") or "",
    } for item in raw_files]
    # GitHub's commit endpoint has a finite file list. Be conservative when
    # the response reaches its documented upper bound.
    return result, len(raw_files) >= 300


def _pull_request_files(repo, event, api_get, max_pages=3):
    number = event.get("source_id")
    if not number:
        return [], False
    collected = []
    truncated = False
    for page in range(1, max_pages + 1):
        path = (
            f"/repos/{urllib.parse.quote(repo['full_name'], safe='/')}/pulls/"
            f"{urllib.parse.quote(str(number), safe='')}/files?per_page=100&page={page}"
        )
        items = api_get(repo, path)
        if not isinstance(items, list):
            break
        collected.extend([{
            "filename": item.get("filename", ""),
            "status": item.get("status", "modified"),
            "additions": item.get("additions", 0),
            "deletions": item.get("deletions", 0),
            "patch": item.get("patch") or "",
        } for item in items])
        if len(items) < 100:
            break
        if page == max_pages:
            truncated = True
    return collected, truncated

def _change_source_sha(event):
    if event.get("event_type") == "commit":
        return event.get("source_id") or ""
    return (event.get("attributes") or {}).get("head_sha") or ""


def analyze_event(event, repo, api_get):
    """Create evidence for an event and an engineering change when a commit SHA exists."""
    if event.get("event_type") not in EVENT_EVIDENCE_TYPES:
        raise ValueError(f"Unsupported event type: {event.get('event_type')}")

    primary = event_evidence(event)
    evidence = [primary]
    if event["event_type"] == "commit":
        files, files_truncated = _commit_files(repo, event, api_get)
    elif event["event_type"] == "pull_request":
        files, files_truncated = _pull_request_files(repo, event, api_get)
    else:
        files, files_truncated = [], False

    observed_at = event.get("observed_at") or isoformat(utc_now())
    file_records = []
    for item in files:
        if not item.get("filename"):
            continue
        record = file_evidence(event, item, observed_at)
        evidence.append(record)
        file_records.append((item, record))

    source_sha = _change_source_sha(event)
    if not source_sha or len(source_sha) < 7:
        return evidence, None

    paths = [item.get("filename", "") for item, _ in file_records]
    category, matched_signals, method = classify_change(event.get("title"), paths)
    evidence_ids = [item["id"] for item in evidence]
    observations = [{
        "text": f"GitHub recorded {event['event_type']} source: {event.get('title') or event.get('source_id')}.",
        "evidence_ids": [primary["id"]],
    }]
    for item, record in file_records:
        observations.append({
            "text": (
                f"GitHub reported changed path {item.get('filename')} "
                f"(status={item.get('status', 'unknown')}, "
                f"additions={item.get('additions', 0)}, deletions={item.get('deletions', 0)})."
            ),
            "evidence_ids": [record["id"]],
        })

    tests_observed = "yes" if any(
        "test" in path.lower() or "spec" in path.lower() for path in paths
    ) else "no"
    pull_request_url = event.get("source_url") if event.get("event_type") == "pull_request" else None
    commit_url = f"https://github.com/{event['repository']}/commit/{source_sha}"
    source = {
        "commit_sha": source_sha,
        "url": valid_source_url(
            commit_url if event.get("event_type") == "pull_request" else event.get("source_url"),
            event["repository"],
        ),
    }
    if pull_request_url:
        source["pull_request_url"] = valid_source_url(pull_request_url, event["repository"])

    change_id = stable_id("change", event.get("event_id"), source_sha)
    change = {
        "schema_version": 2,
        "id": change_id,
        "repository": {
            "full_name": event["repository"],
            "visibility": repo.get("visibility", "public"),
        },
        "source": source,
        "observed_at": observed_at,
        "category": category,
        "classification": {
            "method": method,
            "matched_signals": matched_signals,
        },
        "collection_limits": {
            "files_collected": len(paths),
            "files_truncated": files_truncated,
        },
        "observations": observations,
        "interpretation": {
            "status": "inferred",
            "summary": (
                f"Rule-based triage assigned category '{category}' using the observed "
                "title and changed paths. This does not establish author intent, "
                "correctness, or operational impact."
            ),
            "alternatives": [],
            "open_questions": [
                "What problem or constraint motivated this change?",
                "Which behaviour or invariant is intended to change?",
                "Were tests or benchmarks actually executed, and where is the run evidence?",
            ],
        },
        "validation": {
            "tests_observed": tests_observed,
            "tests_executed": "unknown",
            "tests_passed": "unknown",
            "benchmarks_executed": "unknown",
            "security_review": "unknown",
            "validation_evidence_ids": [],
        },
        "evidence_ids": evidence_ids,
        "confidence": 0.35 if category != "other" else 0.15,
        "lifecycle_status": "observed",
    }
    validate_record(change, "engineering_change.schema.json")
    return evidence, change


def load_registry(config_path, read_token=None):
    config = json.loads(Path(config_path).read_text(encoding="utf-8"))
    if config.get("schema_version") != 1:
        raise RuntimeError("Unsupported repository registry schema_version")
    repositories = {
        item["full_name"]: item
        for item in config.get("repositories", [])
        if item.get("enabled", True)
    }
    private_repositories = [
        item for item in repositories.values()
        if item.get("visibility", "public") == "private"
    ]
    private_config = config.get("private_repository_ingestion", {})
    if private_repositories and not private_config.get("enabled", False):
        raise RuntimeError("Private repository analysis is disabled in the repository registry.")
    if private_repositories and not private_config.get("require_explicit_allowlist", True):
        raise RuntimeError("Private repository analysis requires an explicit allowlist.")
    if private_repositories and not read_token:
        raise RuntimeError("Private repository analysis requires GITHUB_REPOSITORY_READ_TOKEN.")
    return repositories


def make_api_get(read_token=None, public_token=None):
    def api_get(repo, path):
        return github.request(path, api_headers_for_repo(repo, read_token, public_token))
    return api_get


def run_analysis(config_path, state_dir, api_get=None, max_events=20):
    repositories = load_registry(config_path, os.environ.get("GITHUB_REPOSITORY_READ_TOKEN"))
    if not repositories:
        raise RuntimeError("No enabled repositories are configured")
    state_dir = Path(state_dir)
    events_path = state_dir / "events.jsonl"
    events = read_jsonl(events_path)
    event_schema = load_schema("github_event.schema.json")
    event_validator = Draft202012Validator(event_schema, format_checker=FormatChecker())
    evidence_path = state_dir / "evidence.jsonl"
    changes_path = state_dir / "engineering_changes.jsonl"
    processed_path = state_dir / "processed_events.jsonl"

    existing_processed = {
        item.get("event_id") for item in read_jsonl(processed_path) if item.get("event_id")
    }
    scheduled_processed = set(existing_processed)
    api_get = api_get or make_api_get(\n        os.environ.get("GITHUB_REPOSITORY_READ_TOKEN"),\n        os.environ.get("GITHUB_TOKEN"),\n    )
    new_evidence = []
    new_changes = []
    new_processed = []
    skipped_unconfigured = 0
    events_pending = 0
    remaining_budget = max(1, int(max_events))

    for event in events:
        event_id = event.get("event_id")
        if not event_id or event_id in scheduled_processed:
            continue
        event_errors = list(event_validator.iter_errors(event))
        if event_errors:
            first_error = event_errors[0]
            raise ValueError(
                f"Input event {event_id} does not match github_event.schema.json: "
                f"{first_error.message}"
            )
        repo = repositories.get(event.get("repository"))
        if repo is None:
            skipped_unconfigured += 1
            continue
        if remaining_budget <= 0:
            events_pending += 1
            continue
        evidence, change = analyze_event(event, repo, api_get)
        remaining_budget -= 1
        scheduled_processed.add(event_id)
        new_evidence.extend(evidence)
        if change:
            new_changes.append(change)
        new_processed.append({
            "event_id": event_id,
            "processed_at": isoformat(utc_now()),
            "schema_version": 1,
        })

    evidence_written = append_jsonl_atomic(evidence_path, new_evidence)
    changes_written = append_jsonl_atomic(changes_path, new_changes)
    # Mark events processed only after their evidence/change outputs are durable.
    processed_written = append_jsonl_atomic(processed_path, new_processed, id_field="event_id")

    summary = {
        "schema_version": 1,
        "events_available": len(events),
        "events_processed": processed_written,
        "events_pending": events_pending,
        "max_events_per_run": max_events,
        "events_skipped_unconfigured": skipped_unconfigured,
        "evidence_records_written": evidence_written,
        "engineering_changes_written": changes_written,
        "events_path": str(events_path),
        "evidence_path": str(evidence_path),
        "engineering_changes_path": str(changes_path),
        "processed_events_path": str(processed_path),
    }
    atomic_write_json(state_dir / "analysis_summary.json", summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config/repositories.json")
    parser.add_argument("--state-dir", default=os.environ.get("INGESTION_STATE_DIR", "data/ingestion"))
    parser.add_argument("--max-events", type=int, default=int(os.environ.get("ANALYSIS_MAX_EVENTS", "20")))
    args = parser.parse_args()
    print(json.dumps(run_analysis(args.config, args.state_dir, max_events=args.max_events), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

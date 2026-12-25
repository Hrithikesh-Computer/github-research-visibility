#!/usr/bin/env python3
"""Collect bounded, privacy-safe GitHub Actions run health metrics."""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

RETRYABLE = {408, 425, 429, 500, 502, 503, 504}


def parse_time(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc)


def request_json(url: str, token: str, *, opener=None, sleeper=None, attempts: int = 4):
    """GET only api.github.com and retry transient transport/rate-limit failures."""
    if urllib.parse.urlparse(url).scheme != "https" or urllib.parse.urlparse(url).netloc != "api.github.com":
        raise ValueError("Only HTTPS requests to api.github.com are permitted")
    if not token:
        raise RuntimeError("GITHUB_TOKEN is required")
    opener = opener or urllib.request.urlopen
    sleeper = sleeper or time.sleep
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "github-research-visibility-operations",
    }
    for attempt in range(max(1, attempts)):
        request = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with opener(request, timeout=30) as response:
                raw = response.read()
                return json.loads(raw.decode("utf-8")) if raw else {}
        except urllib.error.HTTPError as exc:
            headers_in = exc.headers or {}
            rate_limited = exc.code == 403 and (
                headers_in.get("X-RateLimit-Remaining") == "0" or headers_in.get("Retry-After")
            )
            if (exc.code not in RETRYABLE and not rate_limited) or attempt >= attempts - 1:
                raise RuntimeError(f"GitHub Actions API returned HTTP {exc.code}") from exc
            try:
                delay = min(60.0, max(0.0, float(headers_in.get("Retry-After", 2 ** attempt))))
            except (TypeError, ValueError):
                delay = min(8.0, float(2 ** attempt))
            sleeper(delay)
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
            if attempt >= attempts - 1:
                raise RuntimeError("GitHub Actions API transport failure after retry budget") from exc
            sleeper(min(8.0, float(2 ** attempt)))
    raise RuntimeError("GitHub Actions API retry budget exhausted")


def normalize_run(raw: dict, repository: str) -> dict:
    started = parse_time(raw.get("run_started_at"))
    ended = parse_time(raw.get("updated_at")) if raw.get("status") == "completed" else None
    duration = max(0.0, (ended - started).total_seconds()) if started and ended else None
    return {
        "schema_version": 1,
        "repository": repository,
        "run_id": int(raw["id"]),
        "run_attempt": int(raw.get("run_attempt", 1)),
        "workflow_name": str(raw.get("name") or "Unknown workflow"),
        "workflow_id": raw.get("workflow_id"),
        "head_branch": str(raw.get("head_branch") or ""),
        "event": str(raw.get("event") or ""),
        "status": str(raw.get("status") or "unknown"),
        "conclusion": raw.get("conclusion"),
        "created_at": raw.get("created_at"),
        "run_started_at": raw.get("run_started_at"),
        "updated_at": raw.get("updated_at"),
        "duration_seconds": round(duration, 3) if duration is not None else None,
        "html_url": str(raw.get("html_url") or ""),
    }


def cohort_metrics(rows: list[dict]) -> dict:
    """Summarize one explicitly scoped cohort without mixing it with other runs."""
    completed = [
        row for row in rows
        if row.get("status") == "completed" and row.get("conclusion")
    ]
    successes = sum(row.get("conclusion") == "success" for row in completed)
    failures = sum(
        row.get("conclusion") in {
            "failure", "timed_out", "startup_failure", "action_required"
        }
        for row in completed
    )
    return {
        "observed_run_count": len(rows),
        "completed_run_count": len(completed),
        "successful_run_count": successes,
        "failed_run_count": failures,
        "success_rate_percent": (
            round(100 * successes / len(completed), 2) if completed else None
        ),
    }


def summarize(records: list[dict], generated_at: str) -> dict:
    """Summarize the observed sample and separate it into time and event cohorts."""
    completed = [
        row for row in records
        if row["status"] == "completed" and row.get("conclusion")
    ]
    successes = sum(row["conclusion"] == "success" for row in completed)
    failures = [
        row for row in completed if row.get("conclusion") in {
            "failure", "timed_out", "startup_failure", "action_required"
        }
    ]
    durations = sorted(
        row["duration_seconds"]
        for row in completed
        if row.get("duration_seconds") is not None
    )
    p95 = (
        durations[min(len(durations) - 1, int((len(durations) - 1) * 0.95 + 0.999999))]
        if durations else None
    )
    anchor = parse_time(generated_at) or dt.datetime.now(dt.timezone.utc)

    def created_at(row: dict) -> dt.datetime | None:
        return parse_time(row.get("created_at") or row.get("run_started_at"))

    windowed = {}
    for label, days in (("7d", 7), ("30d", 30)):
        cutoff = anchor - dt.timedelta(days=days)
        rows = [
            row for row in records
            if (stamp := created_at(row)) is not None and cutoff <= stamp <= anchor
        ]
        windowed[label] = cohort_metrics(rows)

    main_rows = [row for row in records if row.get("head_branch") == "main"]
    non_main_rows = [row for row in records if row.get("head_branch") != "main"]
    event_groups: dict[str, list[dict]] = {}
    for row in records:
        event_groups.setdefault(str(row.get("event") or "unknown"), []).append(row)

    return {
        "schema_version": 1,
        "generated_at": generated_at,
        "sample_scope": (
            "Most recent observed GitHub Actions runs fetched from at most five pages "
            "(up to 500 runs). This is not an all-time census or a live-uptime measure."
        ),
        "run_count_observed": len(records),
        "completed_run_count": len(completed),
        "successful_run_count": successes,
        "failed_run_count": len(failures),
        "cancelled_run_count": sum(
            row.get("conclusion") == "cancelled" for row in completed
        ),
        "in_progress_run_count": sum(
            row["status"] != "completed" for row in records
        ),
        "success_rate_percent": (
            round(100 * successes / len(completed), 2) if completed else None
        ),
        "mean_duration_seconds": round(statistics.mean(durations), 3) if durations else None,
        "p95_duration_seconds": round(p95, 3) if p95 is not None else None,
        "windowed_success_rates": windowed,
        "branch_breakdown": {
            "main": cohort_metrics(main_rows),
            "non_main": cohort_metrics(non_main_rows),
        },
        "event_breakdown": {
            event: cohort_metrics(rows)
            for event, rows in sorted(event_groups.items())
        },
        "recent_failures": [
            {
                "run_id": row["run_id"],
                "workflow_name": row["workflow_name"],
                "conclusion": row["conclusion"],
                "updated_at": row.get("updated_at"),
                "html_url": row["html_url"],
                "head_branch": row["head_branch"],
                "event": row.get("event"),
            }
            for row in sorted(
                failures,
                key=lambda item: item.get("updated_at") or "",
                reverse=True,
            )[:20]
        ],
        "cost_reporting": {
            "status": "not_reported",
            "actual_cost_usd": None,
            "note": (
                "GitHub Actions run metadata does not include a verified currency "
                "cost; no cost is estimated."
            ),
        },
        "log_contents_collected": False,
        "credentials_persisted": False,
    }


def collect(repository: str, token: str, state_dir: str | Path, *, opener=None, sleeper=None,
            generated_at: str | None = None, max_pages: int = 5) -> dict:
    if not repository or "/" not in repository:
        raise ValueError("repository must be owner/name")
    if not 1 <= max_pages <= 5:
        raise ValueError("max_pages must be between 1 and 5")
    stamp = generated_at or dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    by_key = {}
    encoded_repo = urllib.parse.quote(repository, safe="/")
    for page in range(1, max_pages + 1):
        url = f"https://api.github.com/repos/{encoded_repo}/actions/runs?per_page=100&page={page}"
        payload = request_json(url, token, opener=opener, sleeper=sleeper)
        batch = payload.get("workflow_runs", []) if isinstance(payload, dict) else []
        for raw in batch:
            try:
                row = normalize_run(raw, repository)
            except (KeyError, TypeError, ValueError):
                continue
            by_key[(row["run_id"], row["run_attempt"])] = row
        if len(batch) < 100:
            break

    target = Path(state_dir) / "operations"
    target.mkdir(parents=True, exist_ok=True)
    history_path = target / "workflow_runs.jsonl"
    previous = []
    if history_path.exists():
        for line_number, line in enumerate(history_path.read_text(encoding="utf-8").splitlines(), 1):
            if line.strip():
                try:
                    previous.append(json.loads(line))
                except json.JSONDecodeError as exc:
                    raise RuntimeError(f"Malformed workflow run history at line {line_number}") from exc
    merged = {(row["run_id"], row.get("run_attempt", 1)): row for row in previous}
    merged.update(by_key)
    history = sorted(merged.values(), key=lambda row: row.get("updated_at") or "", reverse=True)[:1000]
    temporary = history_path.with_suffix(".tmp")
    temporary.write_text("".join(json.dumps(row, sort_keys=True) + "\n" for row in history), encoding="utf-8")
    temporary.replace(history_path)

    summary = summarize(list(by_key.values()), stamp)
    summary["repository"] = repository
    summary["history_records_retained"] = len(history)
    summary["latest_completed_at"] = max(
        (row.get("updated_at") for row in by_key.values()
         if row["status"] == "completed" and row.get("updated_at")),
        default=None,
    )
    summary_path = target / "operations_status.json"
    temporary = summary_path.with_suffix(".tmp")
    temporary.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(summary_path)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", default=os.environ.get("GITHUB_REPOSITORY", ""))
    parser.add_argument("--state-dir", default=os.environ.get("INGESTION_STATE_DIR", "data/ingestion"))
    args = parser.parse_args()
    result = collect(args.repository, os.environ.get("GITHUB_TOKEN", ""), args.state_dir)
    print(json.dumps({
        "repository": result["repository"],
        "run_count_observed": result["run_count_observed"],
        "success_rate_percent": result["success_rate_percent"],
        "failed_run_count": result["failed_run_count"],
        "cost_reporting": result["cost_reporting"]["status"],
        "credentials_persisted": False,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

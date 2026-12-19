#!/usr/bin/env python3
"""Poll configured GitHub repositories and persist deduplicated change events.

This is a polling reconciler, not a webhook receiver. Repository data is treated
as untrusted source material and is kept separate from AI-generated analysis.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import sys
import tempfile
import urllib.parse
import uuid
from pathlib import Path

import generate_visibility_report as github

EVENT_TYPES = ("commit", "pull_request", "release", "issue")


def utc_now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def isoformat(value):
    if isinstance(value, str):
        return value
    return value.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_time(value):
    if not value:
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(dt.timezone.utc)
    except (TypeError, ValueError):
        return None


def overlap_since(value, seconds):
    parsed = parse_time(value)
    if parsed is None:
        return None
    return isoformat(parsed - dt.timedelta(seconds=seconds))


def api_headers_for_repo(repo, read_token=None, public_token=None):
    """Authenticate public reads with the workflow token; private reads need a dedicated token."""
    headers = dict(github.BASE_HEADERS)
    visibility = repo.get("visibility", "public")
    if visibility == "private":
        if not read_token:
            raise RuntimeError(
                f"Private repository {repo['full_name']} is enabled but "
                "GITHUB_REPOSITORY_READ_TOKEN is not configured."
            )
        headers["Authorization"] = f"Bearer {read_token}"
    elif visibility == "public":
        # The workflow token is scoped to this platform repository. It is used
        # only to authenticate public API reads and obtain the higher rate limit;
        # it does not enable private-source ingestion or grant cross-repository
        # private access.
        if public_token:
            headers["Authorization"] = f"Bearer {public_token}"
    else:
        raise ValueError(f"Unsupported repository visibility: {visibility}")
    return headers


def make_api_get(read_token=None, public_token=None):
    def api_get(repo, path):
        headers = api_headers_for_repo(repo, read_token, public_token)
        return github.request(path, headers)
    return api_get


def event_identifier(event_type, repository, source_id, source_version):
    seed = "|".join((event_type, repository, str(source_id), str(source_version or "")))
    digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()
    return f"{event_type}:{digest}"


def excerpt(value, limit=1200):
    value = (value or "").strip()
    return value[:limit]


def _event(repo, event_type, source_id, source_version, occurred_at,
           source_url, title="", summary="", author_login=None, attributes=None,
           observed_at=None):
    observed_at = observed_at or isoformat(utc_now())
    return {
        "schema_version": 1,
        "event_id": event_identifier(event_type, repo["full_name"], source_id, source_version),
        "event_type": event_type,
        "repository": repo["full_name"],
        "source_id": str(source_id),
        "source_version": str(source_version or ""),
        "source_url": source_url or "",
        "occurred_at": occurred_at or observed_at,
        "observed_at": observed_at,
        "title": excerpt(title, 300),
        "summary": excerpt(summary),
        "author_login": author_login or "",
        "attributes": attributes or {},
    }


def normalize_commit(repo, item, observed_at):
    commit = item.get("commit") or {}
    author = commit.get("author") or {}
    committer = commit.get("committer") or {}
    message = (commit.get("message") or "Commit").splitlines()[0]
    sha = item.get("sha") or ""
    return _event(
        repo, "commit", sha, sha,
        author.get("date") or committer.get("date") or observed_at,
        item.get("html_url") or item.get("url"),
        title=message,
        summary=message,
        author_login=(item.get("author") or {}).get("login"),
        attributes={"commit_sha": sha},
        observed_at=observed_at,
    )


def normalize_pull_request(repo, item, observed_at):
    number = item.get("number")
    updated = item.get("updated_at") or item.get("created_at") or observed_at
    labels = [x.get("name", "") for x in item.get("labels") or [] if x.get("name")]
    return _event(
        repo, "pull_request", number, updated,
        item.get("created_at") or updated,
        item.get("html_url"),
        title=item.get("title"),
        summary=item.get("body"),
        author_login=(item.get("user") or {}).get("login"),
        attributes={
            "state": item.get("state", ""),
            "draft": bool(item.get("draft", False)),
            "merged_at": item.get("merged_at") or "",
            "base_ref": (item.get("base") or {}).get("ref", ""),
            "head_ref": (item.get("head") or {}).get("ref", ""),
            "head_sha": (item.get("head") or {}).get("sha", ""),
            "labels": labels,
        },
        observed_at=observed_at,
    )


def normalize_release(repo, item, observed_at):
    release_id = item.get("id")
    published = item.get("published_at") or item.get("created_at") or observed_at
    updated = item.get("updated_at") or published
    return _event(
        repo, "release", release_id, updated, published,
        item.get("html_url"),
        title=item.get("name") or item.get("tag_name"),
        summary=item.get("body"),
        author_login=(item.get("author") or {}).get("login"),
        attributes={
            "tag_name": item.get("tag_name", ""),
            "draft": bool(item.get("draft", False)),
            "prerelease": bool(item.get("prerelease", False)),
        },
        observed_at=observed_at,
    )


def normalize_issue(repo, item, observed_at):
    number = item.get("number")
    updated = item.get("updated_at") or item.get("created_at") or observed_at
    labels = [x.get("name", "") for x in item.get("labels") or [] if x.get("name")]
    return _event(
        repo, "issue", number, updated,
        item.get("created_at") or updated,
        item.get("html_url"),
        title=item.get("title"),
        summary=item.get("body"),
        author_login=(item.get("user") or {}).get("login"),
        attributes={
            "state": item.get("state", ""),
            "state_reason": item.get("state_reason") or "",
            "labels": labels,
        },
        observed_at=observed_at,
    )


class GitHubEventCollector:
    def __init__(self, api_get, clock=utc_now, page_size=100, max_pages=10,
                 bootstrap_limit=30, overlap_seconds=300):
        self.api_get = api_get
        self.clock = clock
        self.page_size = page_size
        self.max_pages = max_pages
        self.bootstrap_limit = bootstrap_limit
        self.overlap_seconds = overlap_seconds

    def _get_list(self, repo, path):
        result = self.api_get(repo, path)
        if result is None:
            return []
        if not isinstance(result, list):
            raise RuntimeError(f"Expected a list response for {path}")
        return result

    def _collect_commits(self, repo, previous_state, observed_at):
        """Collect commits without advancing a high-water mark past an unscanned backlog."""
        previous_sha = previous_state.get("last_seen_commit_sha") or ""
        target_sha = previous_state.get("commit_scan_target_sha") or ""
        next_page = int(previous_state.get("commit_scan_next_page") or 1)
        truncated = False
        history_rewritten = False

        if not previous_sha:
            path = (
                f"/repos/{urllib.parse.quote(repo['full_name'], safe='/')}/commits"
                f"?per_page={self.bootstrap_limit}&page=1"
            )
            items = self._get_list(repo, path)
            if not items:
                return [], {
                    "last_seen_commit_sha": "",
                    "commit_scan_target_sha": "",
                    "commit_scan_next_page": 1,
                    "commit_scan_truncated": False,
                    "commit_history_rewritten": False,
                }
            events = [normalize_commit(repo, item, observed_at) for item in items if item.get("sha")]
            checkpoint = items[0].get("sha") or ""
            return events, {
                "last_seen_commit_sha": checkpoint,
                "commit_scan_target_sha": "",
                "commit_scan_next_page": 1,
                "commit_scan_truncated": False,
                "commit_history_rewritten": False,
            }

        if not target_sha:
            head_path = (
                f"/repos/{urllib.parse.quote(repo['full_name'], safe='/')}/commits"
                "?per_page=1&page=1"
            )
            head_items = self._get_list(repo, head_path)
            if not head_items or not head_items[0].get("sha"):
                return [], {
                    "last_seen_commit_sha": previous_sha,
                    "commit_scan_target_sha": "",
                    "commit_scan_next_page": 1,
                    "commit_scan_truncated": False,
                    "commit_history_rewritten": False,
                }
            target_sha = head_items[0]["sha"]
            if target_sha == previous_sha:
                return [], {
                    "last_seen_commit_sha": previous_sha,
                    "commit_scan_target_sha": "",
                    "commit_scan_next_page": 1,
                    "commit_scan_truncated": False,
                    "commit_history_rewritten": False,
                }
            next_page = 1

        events = []
        found_checkpoint = False
        exhausted_history = False
        for page in range(next_page, next_page + self.max_pages):
            path = (
                f"/repos/{urllib.parse.quote(repo['full_name'], safe='/')}/commits"
                f"?sha={urllib.parse.quote(target_sha)}"
                f"&per_page={self.page_size}&page={page}"
            )
            items = self._get_list(repo, path)
            if not items:
                exhausted_history = True
                break

            for item in items:
                sha = item.get("sha")
                if sha == previous_sha:
                    found_checkpoint = True
                    break
                if sha:
                    events.append(normalize_commit(repo, item, observed_at))

            if found_checkpoint:
                break
            if len(items) < self.page_size:
                exhausted_history = True
                break

        if found_checkpoint or exhausted_history:
            history_rewritten = exhausted_history and not found_checkpoint
            new_checkpoint = target_sha
            pending_target = ""
            pending_page = 1
        else:
            new_checkpoint = previous_sha
            pending_target = target_sha
            pending_page = next_page + self.max_pages
            truncated = True

        return events, {
            "last_seen_commit_sha": new_checkpoint,
            "commit_scan_target_sha": pending_target,
            "commit_scan_next_page": pending_page,
            "commit_scan_truncated": truncated,
            "commit_history_rewritten": history_rewritten,
        }

    def _collect_updated_endpoint(self, repo, endpoint, event_type, cursor,
                                  normalizer, observed_at, issue_endpoint=False):
        # Releases are ordered by creation time, not reliably by update time.
        # Scan a bounded recent page window each run and deduplicate by updated_at.
        if event_type == "release":
            cutoff = None
            page_size = self.page_size
            max_pages = self.max_pages
        else:
            cutoff = overlap_since(cursor, self.overlap_seconds) if cursor else None
            page_size = self.page_size if cutoff else self.bootstrap_limit
            max_pages = self.max_pages if cutoff else 1
        events = []
        latest = cursor or ""
        stopped_on_old = False
        scan_truncated = False

        for page in range(1, max_pages + 1):
            query = f"?per_page={page_size}&page={page}"
            if event_type == "pull_request":
                query += "&state=all&sort=updated&direction=desc"
            elif event_type == "issue":
                query += "&state=all&sort=updated&direction=desc"
                if cutoff:
                    query += "&since=" + urllib.parse.quote(cutoff, safe=":")
            elif event_type == "release":
                pass

            path = f"/repos/{urllib.parse.quote(repo['full_name'], safe='/')}/{endpoint}{query}"
            items = self._get_list(repo, path)
            if not items:
                break

            for item in items:
                if issue_endpoint and item.get("pull_request"):
                    continue

                if event_type == "pull_request":
                    version = item.get("updated_at") or item.get("created_at") or ""
                elif event_type == "issue":
                    version = item.get("updated_at") or item.get("created_at") or ""
                else:
                    version = item.get("updated_at") or item.get("published_at") or item.get("created_at") or ""

                if cutoff and version and parse_time(version) and parse_time(version) < parse_time(cutoff):
                    stopped_on_old = True
                    break

                if version and (not latest or (parse_time(version) or dt.datetime.min.replace(tzinfo=dt.timezone.utc)) > (parse_time(latest) or dt.datetime.min.replace(tzinfo=dt.timezone.utc))):
                    latest = version

                events.append(normalizer(repo, item, observed_at))

            if stopped_on_old or len(items) < page_size:
                break
            if page == max_pages:
                scan_truncated = True

        return events, latest, scan_truncated

    def collect_repository(self, repo, previous_state):
        observed_at = isoformat(self.clock())
        cursors = previous_state.get("cursors") or {}

        commit_events, commit_state = self._collect_commits(
            repo, previous_state, observed_at
        )
        pull_events, pull_cursor, pull_truncated = self._collect_updated_endpoint(
            repo, "pulls", "pull_request", cursors.get("pull_request"),
            normalize_pull_request, observed_at
        )
        release_events, release_cursor, release_truncated = self._collect_updated_endpoint(
            repo, "releases", "release", cursors.get("release"),
            normalize_release, observed_at
        )
        issue_events, issue_cursor, issue_truncated = self._collect_updated_endpoint(
            repo, "issues", "issue", cursors.get("issue"),
            normalize_issue, observed_at, issue_endpoint=True
        )

        updated_state = {
            "last_successful_poll_at": observed_at,
            **commit_state,
            "cursors": {
                "pull_request": pull_cursor,
                "release": release_cursor,
                "issue": issue_cursor,
            },
            "activity_scan_truncated": {
                "pull_request": pull_truncated,
                "release": release_truncated,
                "issue": issue_truncated,
            },
        }
        return commit_events + pull_events + release_events + issue_events, updated_state


def load_state(state_dir):
    path = Path(state_dir) / "state.json"
    if path.is_symlink():
        raise RuntimeError(f"Ingestion state must not be a symlink: {path}")
    if not path.exists():
        return {"schema_version": 1, "repositories": {}}
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Cannot read ingestion state: {path}") from exc
    if (
        not isinstance(state, dict)
        or state.get("schema_version") != 1
        or not isinstance(state.get("repositories"), dict)
    ):
        raise RuntimeError(f"Unsupported or malformed ingestion state: {path}")
    for repository, checkpoint in state["repositories"].items():
        if not isinstance(repository, str) or not repository.strip() or not isinstance(checkpoint, dict):
            raise RuntimeError(f"Malformed repository checkpoint in ingestion state: {path}")
    return state


def load_event_ids(events_path):
    ids = set()
    if events_path.is_symlink():
        raise RuntimeError(f"Ingestion event log must not be a symlink: {events_path}")
    if not events_path.exists():
        return ids
    with events_path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"Malformed event JSON at {events_path}:{line_number}") from exc
            if not isinstance(event, dict):
                raise RuntimeError(f"Event must be a JSON object at {events_path}:{line_number}")
            event_id = event.get("event_id")
            if not isinstance(event_id, str) or not event_id.strip():
                raise RuntimeError(f"Missing or invalid event_id at {events_path}:{line_number}")
            ids.add(event_id)
    return ids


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


def append_events_atomic(path, events):
    """Append JSONL events through a temporary file and atomic replacement."""
    if not events:
        return
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as target:
            if path.exists():
                with path.open("rb") as source:
                    shutil.copyfileobj(source, target)
            for event in events:
                target.write(json.dumps(event, sort_keys=True).encode("utf-8") + b"\n")
            target.flush()
            os.fsync(target.fileno())
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
def run_ingestion(config_path, state_dir, api_get=None, clock=utc_now):
    config = json.loads(Path(config_path).read_text(encoding="utf-8"))
    if config.get("schema_version") != 1:
        raise RuntimeError("Unsupported repository registry schema_version")
    repositories = [r for r in config.get("repositories", []) if r.get("enabled", True)]
    if not repositories:
        raise RuntimeError("No enabled repositories are configured")

    private_repositories = [r for r in repositories if r.get("visibility", "public") == "private"]
    private_config = config.get("private_repository_ingestion", {})
    if private_repositories and not private_config.get("enabled", False):
        raise RuntimeError("Private repository ingestion is disabled in the repository registry.")
    if private_repositories and not os.environ.get("GITHUB_REPOSITORY_READ_TOKEN"):
        raise RuntimeError("Private repositories require GITHUB_REPOSITORY_READ_TOKEN.")
    if private_repositories and not private_config.get("require_explicit_allowlist", True):
        raise RuntimeError("Private repository ingestion requires an explicit allowlist.")

    state_dir = Path(state_dir)
    state_dir.mkdir(parents=True, exist_ok=True)
    events_path = state_dir / "events.jsonl"
    state = load_state(state_dir)
    known_ids = load_event_ids(events_path)
    collector = GitHubEventCollector(
        api_get or make_api_get(\n            os.environ.get("GITHUB_REPOSITORY_READ_TOKEN"),\n            os.environ.get("GITHUB_TOKEN"),\n        ),
        clock=clock,
        page_size=int(config.get("polling", {}).get("page_size", 100)),
        max_pages=int(config.get("polling", {}).get("max_pages", 10)),
        bootstrap_limit=int(config.get("polling", {}).get("bootstrap_limit", 30)),
        overlap_seconds=int(config.get("polling", {}).get("overlap_seconds", 300)),
    )

    run_id = str(uuid.uuid4())
    started_at = isoformat(clock())
    repository_results = []
    new_events = []
    try:
        for repo in repositories:
            name = repo["full_name"]
            if repo.get("visibility", "public") == "private" and not os.environ.get("GITHUB_REPOSITORY_READ_TOKEN"):
                raise RuntimeError(
                    f"Private repository {name} is enabled but "
                    "GITHUB_REPOSITORY_READ_TOKEN is not configured."
                )
            previous = state["repositories"].get(name, {})
            try:
                events, updated_repo_state = collector.collect_repository(repo, previous)
            except Exception as exc:
                repository_results.append({
                    "repository": name,
                    "status": "failed",
                    "error_type": type(exc).__name__,
                })
                failure_report = {
                    "schema_version": 1,
                    "run_id": run_id,
                    "status": "failed",
                    "started_at": started_at,
                    "finished_at": isoformat(clock()),
                    "repositories": repository_results,
                    "checkpoint_committed": False,
                    "event_log_committed": False,
                }
                operations_dir = state_dir / "operations"
                atomic_write_json(operations_dir / "last_ingestion_run.json", failure_report)
                append_events_atomic(operations_dir / "ingestion_runs.jsonl", [failure_report])
                raise
            added = 0
            for event in events:
                if event["event_id"] not in known_ids:
                    known_ids.add(event["event_id"])
                    new_events.append(event)
                    added += 1
            updated_repo_state["visibility"] = repo.get("visibility", "public")
            state["repositories"][name] = updated_repo_state
            repository_results.append({
                "repository": name,
                "status": "success",
                "events_observed": len(events),
                "new_events": added,
                "commit_scan_truncated": bool(updated_repo_state.get("commit_scan_truncated")),
                "activity_scan_truncated": updated_repo_state.get("activity_scan_truncated", {}),
            })
    except Exception:
        raise

    append_events_atomic(events_path, new_events)

    state["updated_at"] = isoformat(clock())
    atomic_write_json(state_dir / "state.json", state)
    success_report = {
        "schema_version": 1,
        "run_id": run_id,
        "status": "success",
        "started_at": started_at,
        "finished_at": isoformat(clock()),
        "repositories": repository_results,
        "repositories_scanned": len(repositories),
        "new_events": len(new_events),
        "checkpoint_committed": True,
        "event_log_committed": True,
    }
    operations_dir = state_dir / "operations"
    atomic_write_json(operations_dir / "last_ingestion_run.json", success_report)
    append_events_atomic(operations_dir / "ingestion_runs.jsonl", [success_report])

    counts = {name: 0 for name in EVENT_TYPES}
    for event in new_events:
        counts[event["event_type"]] += 1

    return {
        "repositories_scanned": len(repositories),
        "new_events": len(new_events),
        "event_counts": counts,
        "commit_scan_truncated": [
            name for name, value in state["repositories"].items()
            if value.get("commit_scan_truncated")
        ],
        "activity_scan_truncated": {
            name: value.get("activity_scan_truncated", {})
            for name, value in state["repositories"].items()
            if any((value.get("activity_scan_truncated") or {}).values())
        },
        "events_path": str(events_path),
        "state_path": str(state_dir / "state.json"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config/repositories.json")
    parser.add_argument(
        "--state-dir",
        default=os.environ.get("INGESTION_STATE_DIR", "data/ingestion"),
    )
    args = parser.parse_args()
    result = run_ingestion(args.config, args.state_dir)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import sys
from datetime import datetime, timezone

MODULE = Path(__file__).parents[1] / "scripts" / "ingest_github_events.py"
sys.path.insert(0, str(MODULE.parent))
SPEC = importlib.util.spec_from_file_location("github_ingestion", MODULE)
INGEST = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(INGEST)


class FakeGitHub:
    def __init__(self):
        self.responses = {}

    def set(self, suffix, value):
        self.responses[suffix] = value

    def get(self, repo, path):
        for suffix, value in self.responses.items():
            if suffix in path:
                return value
        return []


class IngestionTests(unittest.TestCase):
    def setUp(self):
        self.repo = {
            "full_name": "octocat/example",
            "visibility": "public",
            "enabled": True,
        }
        self.now = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)
        self.fake = FakeGitHub()
        self.fake.set("/commits?", [{
            "sha": "1234567890abcdef",
            "html_url": "https://github.com/octocat/example/commit/1234567890abcdef",
            "commit": {
                "message": "Harden retry handling\n\nMore details",
                "author": {"date": "2026-12-18T09:00:00Z"},
                "committer": {"date": "2026-12-18T09:00:00Z"}
            },
            "author": {"login": "octocat"}
        }])
        self.fake.set("/pulls?", [])
        self.fake.set("/releases?", [])
        self.fake.set("/issues?", [])

    def test_bootstrap_collects_a_commit_event(self):
        collector = INGEST.GitHubEventCollector(
            self.fake.get, clock=lambda: self.now, bootstrap_limit=30
        )
        events, checkpoint = collector.collect_repository(self.repo, {})
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["event_type"], "commit")
        self.assertEqual(events[0]["source_id"], "1234567890abcdef")
        self.assertEqual(checkpoint["last_seen_commit_sha"], "1234567890abcdef")
        self.assertEqual(checkpoint["commit_scan_target_sha"], "")

    def test_same_commit_is_not_recollected_after_checkpoint(self):
        collector = INGEST.GitHubEventCollector(
            self.fake.get, clock=lambda: self.now, bootstrap_limit=30
        )
        events, checkpoint = collector.collect_repository(self.repo, {})
        again, _ = collector.collect_repository(self.repo, checkpoint)
        self.assertEqual(len(events), 1)
        self.assertEqual(again, [])

    def test_incremental_commit_scan_resumes_without_advancing_checkpoint_early(self):
        pages = {
            1: [{
                "sha": "new-commit-a",
                "html_url": "https://github.com/octocat/example/commit/new-commit-a",
                "commit": {"message": "new a", "author": {"date": "2026-12-18T09:30:00Z"}},
            }],
            2: [{
                "sha": "old-checkpoint",
                "html_url": "https://github.com/octocat/example/commit/old-checkpoint",
                "commit": {"message": "old", "author": {"date": "2026-12-17T09:00:00Z"}},
            }],
        }

        def api_get(repo, path):
            if "/commits?" not in path:
                return []
            if "sha=" not in path:
                return [{"sha": "new-head"}]
            query = path.split("?", 1)[1]
            page = int(next(part.split("=", 1)[1] for part in query.split("&") if part.startswith("page=")))
            return pages.get(page, [])

        collector = INGEST.GitHubEventCollector(
            api_get, clock=lambda: self.now, page_size=1, max_pages=1
        )
        first_events, first_state = collector._collect_commits(
            self.repo,
            {"last_seen_commit_sha": "old-checkpoint"},
            "2026-12-18T10:00:00Z",
        )
        self.assertEqual([e["source_id"] for e in first_events], ["new-commit-a"])
        self.assertEqual(first_state["last_seen_commit_sha"], "old-checkpoint")
        self.assertEqual(first_state["commit_scan_target_sha"], "new-head")
        self.assertEqual(first_state["commit_scan_next_page"], 2)
        self.assertTrue(first_state["commit_scan_truncated"])

        second_events, second_state = collector._collect_commits(
            self.repo,
            {**first_state, "last_seen_commit_sha": "old-checkpoint"},
            "2026-12-18T10:01:00Z",
        )
        self.assertEqual(second_events, [])
        self.assertEqual(second_state["last_seen_commit_sha"], "new-head")
        self.assertEqual(second_state["commit_scan_target_sha"], "")
        self.assertFalse(second_state["commit_scan_truncated"])

    def test_event_id_is_stable_for_same_source_revision(self):
        one = INGEST.normalize_pull_request(self.repo, {
            "number": 7,
            "updated_at": "2026-12-18T09:00:00Z",
            "created_at": "2026-12-18T08:00:00Z",
            "html_url": "https://github.com/octocat/example/pull/7",
            "title": "Add validation",
            "user": {"login": "octocat"},
            "base": {"ref": "main"},
            "head": {"ref": "feature", "sha": "abcdef1234567"}
        }, "2026-12-18T10:00:00Z")
        duplicate = INGEST.normalize_pull_request(self.repo, {
            "number": 7,
            "updated_at": "2026-12-18T09:00:00Z",
            "created_at": "2026-12-18T08:00:00Z",
            "html_url": "https://github.com/octocat/example/pull/7",
            "title": "Add validation",
            "user": {"login": "octocat"},
            "base": {"ref": "main"},
            "head": {"ref": "feature", "sha": "abcdef1234567"}
        }, "2026-12-18T10:00:00Z")
        self.assertEqual(one["event_id"], duplicate["event_id"])

    def test_updated_pull_request_creates_new_event_revision(self):
        common = {
            "number": 7,
            "created_at": "2026-12-18T08:00:00Z",
            "html_url": "https://github.com/octocat/example/pull/7",
            "title": "Add validation",
            "user": {"login": "octocat"}
        }
        first = INGEST.normalize_pull_request(
            self.repo, {**common, "updated_at": "2026-12-18T09:00:00Z"},
            "2026-12-18T10:00:00Z"
        )
        second = INGEST.normalize_pull_request(
            self.repo, {**common, "updated_at": "2026-12-18T09:30:00Z"},
            "2026-12-18T10:00:00Z"
        )
        self.assertNotEqual(first["event_id"], second["event_id"])

    def test_release_revision_uses_updated_at_not_published_at(self):
        common = {
            "id": 42,
            "published_at": "2026-11-01T09:00:00Z",
            "created_at": "2026-11-01T09:00:00Z",
            "html_url": "https://github.com/octocat/example/releases/1",
            "tag_name": "v1.0.0",
        }
        first = INGEST.normalize_release(
            self.repo, {**common, "updated_at": "2026-12-01T09:00:00Z"},
            "2026-12-18T10:00:00Z"
        )
        edited = INGEST.normalize_release(
            self.repo, {**common, "updated_at": "2026-12-18T09:00:00Z"},
            "2026-12-18T10:00:00Z"
        )
        self.assertNotEqual(first["event_id"], edited["event_id"])

    def test_release_reconciliation_scans_past_first_page_even_with_cursor(self):
        pages = {
            1: [{
                "id": 42,
                "published_at": "2026-11-01T09:00:00Z",
                "created_at": "2026-11-01T09:00:00Z",
                "updated_at": "2026-12-18T09:00:00Z",
                "html_url": "https://github.com/octocat/example/releases/42",
                "tag_name": "v1.0.0"
            }],
            2: [{
                "id": 41,
                "published_at": "2026-10-01T09:00:00Z",
                "created_at": "2026-10-01T09:00:00Z",
                "updated_at": "2026-12-17T09:00:00Z",
                "html_url": "https://github.com/octocat/example/releases/41",
                "tag_name": "v0.9.0"
            }]
        }
        paths_seen = []

        def api_get(repo, path):
            paths_seen.append(path)
            page = int(next(part.split("=", 1)[1] for part in path.split("?", 1)[1].split("&") if part.startswith("page=")))
            return pages.get(page, [])

        collector = INGEST.GitHubEventCollector(
            api_get, clock=lambda: self.now, page_size=1, max_pages=2
        )
        events, cursor, truncated = collector._collect_updated_endpoint(
            self.repo, "releases", "release", "2026-12-18T08:00:00Z",
            INGEST.normalize_release, "2026-12-18T10:00:00Z"
        )
        self.assertEqual(len(events), 2)
        self.assertEqual(cursor, "2026-12-18T09:00:00Z")
        self.assertTrue(truncated)
        self.assertEqual(len(paths_seen), 2)

    def test_pull_requests_are_not_misclassified_as_issues(self):
        self.fake.set("/issues?", [{
            "number": 7,
            "pull_request": {"url": "https://api.github.com/repos/octocat/example/pulls/7"},
            "updated_at": "2026-12-18T09:00:00Z"
        }])
        collector = INGEST.GitHubEventCollector(
            self.fake.get, clock=lambda: self.now, bootstrap_limit=30
        )
        events, _ = collector.collect_repository(self.repo, {})
        self.assertFalse(any(event["event_type"] == "issue" for event in events))

    def test_private_repository_requires_a_separate_read_token(self):
        with self.assertRaisesRegex(RuntimeError, "GITHUB_REPOSITORY_READ_TOKEN"):
            INGEST.api_headers_for_repo(
                {"full_name": "octocat/private", "visibility": "private"},
                read_token=None
            )

    def test_public_repository_uses_workflow_token_for_authenticated_reads(self):
        headers = INGEST.api_headers_for_repo(
            {"full_name": "octocat/public", "visibility": "public"},
            read_token="private-only-token",
            public_token="workflow-token",
        )
        self.assertEqual(headers["Authorization"], "Bearer workflow-token")

    def test_public_repository_does_not_reuse_private_repository_token(self):
        headers = INGEST.api_headers_for_repo(
            {"full_name": "octocat/public", "visibility": "public"},
            read_token="private-only-token",
        )
        self.assertNotIn("Authorization", headers)

    def test_event_log_write_is_append_only_and_atomic(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "events.jsonl"
            first = {"event_id": "first", "event_type": "commit"}
            second = {"event_id": "second", "event_type": "issue"}
            INGEST.append_events_atomic(path, [first])
            INGEST.append_events_atomic(path, [second])
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            leftovers = list(Path(temp).glob("events.jsonl.*"))
        self.assertEqual([row["event_id"] for row in rows], ["first", "second"])
        self.assertEqual(leftovers, [])

    def test_run_persists_events_and_deduplicates_repeated_scans(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config_path = root / "repositories.json"
            state_dir = root / "ingestion"
            config_path.write_text(json.dumps({
                "schema_version": 1,
                "repositories": [self.repo],
                "polling": {"bootstrap_limit": 30, "page_size": 100, "max_pages": 2, "overlap_seconds": 300}
            }), encoding="utf-8")

            first = INGEST.run_ingestion(
                config_path, state_dir, api_get=self.fake.get,
                clock=lambda: self.now
            )
            second = INGEST.run_ingestion(
                config_path, state_dir, api_get=self.fake.get,
                clock=lambda: self.now
            )
            lines = (state_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
            state = json.loads((state_dir / "state.json").read_text(encoding="utf-8"))

        self.assertEqual(first["new_events"], 1)
        self.assertEqual(second["new_events"], 0)
        self.assertEqual(len(lines), 1)
        self.assertIn("octocat/example", state["repositories"])

    def test_run_history_records_success_and_deduplicates_runs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config_path = root / "repositories.json"
            state_dir = root / "ingestion"
            config_path.write_text(json.dumps({
                "schema_version": 1,
                "repositories": [self.repo],
                "polling": {"bootstrap_limit": 30, "page_size": 100, "max_pages": 2, "overlap_seconds": 300}
            }), encoding="utf-8")
            INGEST.run_ingestion(config_path, state_dir, api_get=self.fake.get, clock=lambda: self.now)
            INGEST.run_ingestion(config_path, state_dir, api_get=self.fake.get, clock=lambda: self.now)
            history = [json.loads(line) for line in (state_dir / "operations" / "ingestion_runs.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(history), 2)
        self.assertEqual([row["status"] for row in history], ["success", "success"])
        self.assertEqual(history[0]["new_events"], 1)
        self.assertEqual(history[1]["new_events"], 0)

    def test_run_history_records_repository_failure_without_checkpoint_commit(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config_path = root / "repositories.json"
            state_dir = root / "ingestion"
            config_path.write_text(json.dumps({
                "schema_version": 1, "repositories": [self.repo]
            }), encoding="utf-8")
            with self.assertRaises(Exception):
                INGEST.run_ingestion(config_path, state_dir, api_get=lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("api unavailable")), clock=lambda: self.now)
            history = [json.loads(line) for line in (state_dir / "operations" / "ingestion_runs.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertFalse((state_dir / "state.json").exists())
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["status"], "failed")
        self.assertFalse(history[0]["checkpoint_committed"])


if __name__ == "__main__":
    unittest.main()

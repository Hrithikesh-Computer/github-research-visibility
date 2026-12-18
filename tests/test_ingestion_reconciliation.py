import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ingest_github_events as ingestion


def commit(sha, date="2026-01-01T00:00:00Z"):
    return {
        "sha": sha,
        "html_url": f"https://github.com/example/public/commit/{sha}",
        "commit": {
            "message": f"Commit {sha}",
            "author": {"date": date},
            "committer": {"date": date},
        },
        "author": {"login": "contributor"},
    }


class CommitReconciliationTests(unittest.TestCase):
    def test_truncated_backlog_does_not_advance_checkpoint_and_resumes(self):
        repo = {
            "full_name": "example/public",
            "visibility": "public",
        }
        clock = lambda: datetime(2026, 1, 2, tzinfo=timezone.utc)
        collector = ingestion.GitHubEventCollector(
            api_get=lambda *_: [],
            clock=clock,
            page_size=2,
            max_pages=1,
            bootstrap_limit=2,
        )
        previous = {
            "last_seen_commit_sha": "old",
            "commit_scan_target_sha": "",
            "commit_scan_next_page": 1,
        }
        calls = []

        def first_scan(_repo, path):
            calls.append(path)
            if path.endswith("/commits?per_page=1&page=1"):
                return [commit("new")]
            if "sha=new" in path and "page=1" in path:
                return [commit("new"), commit("middle")]
            raise AssertionError(f"Unexpected API path: {path}")

        collector.api_get = first_scan
        first_events, first_state = collector._collect_commits(
            repo, previous, "2026-01-02T00:00:00Z"
        )

        self.assertEqual([e["source_id"] for e in first_events], ["new", "middle"])
        self.assertEqual(first_state["last_seen_commit_sha"], "old")
        self.assertEqual(first_state["commit_scan_target_sha"], "new")
        self.assertEqual(first_state["commit_scan_next_page"], 2)
        self.assertTrue(first_state["commit_scan_truncated"])

        def resumed_scan(_repo, path):
            calls.append(path)
            if "sha=new" in path and "page=2" in path:
                return [commit("old")]
            raise AssertionError(f"Unexpected API path: {path}")

        collector.api_get = resumed_scan
        second_events, second_state = collector._collect_commits(
            repo, first_state, "2026-01-02T00:06:00Z"
        )

        self.assertEqual([e["source_id"] for e in second_events], ["old"])
        self.assertEqual(second_state["last_seen_commit_sha"], "new")
        self.assertEqual(second_state["commit_scan_target_sha"], "")
        self.assertEqual(second_state["commit_scan_next_page"], 1)
        self.assertFalse(second_state["commit_scan_truncated"])


if __name__ == "__main__":
    unittest.main()

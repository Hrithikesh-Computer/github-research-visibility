import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ingest_github_events as ingestion


class PersistentIngestionContractTests(unittest.TestCase):
    def test_second_run_deduplicates_existing_event_and_preserves_checkpoint(self):
        config = {
            "schema_version": 1,
            "repositories": [{"full_name": "example/public", "visibility": "public", "enabled": True}],
            "polling": {"bootstrap_limit": 30, "page_size": 100, "max_pages": 10, "overlap_seconds": 300},
            "private_repository_ingestion": {"enabled": False, "require_explicit_allowlist": True},
        }
        event = {
            "schema_version": 1, "event_id": "commit:stable", "event_type": "commit",
            "repository": "example/public", "source_id": "abc", "source_version": "abc",
            "source_url": "https://github.com/example/public/commit/abc",
            "occurred_at": "2026-01-01T00:00:00Z", "observed_at": "2026-01-01T00:00:00Z",
            "title": "Initial commit", "summary": "Initial commit", "author_login": "",
            "attributes": {"commit_sha": "abc"},
        }
        class Collector:
            def __init__(self, *args, **kwargs): pass
            def collect_repository(self, repo, previous):
                return [event], {
                    "last_successful_poll_at": "2026-01-01T00:00:00Z",
                    "last_seen_commit_sha": "abc", "commit_scan_target_sha": "",
                    "commit_scan_next_page": 1, "commit_scan_truncated": False,
                    "commit_history_rewritten": False, "cursors": {},
                    "activity_scan_truncated": {},
                }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = root / "repositories.json"
            cfg.write_text(json.dumps(config), encoding="utf-8")
            state_dir = root / "state"
            with patch.object(ingestion, "GitHubEventCollector", Collector):
                first = ingestion.run_ingestion(cfg, state_dir, api_get=lambda *_: [])
                second = ingestion.run_ingestion(cfg, state_dir, api_get=lambda *_: [])
            self.assertEqual(first["new_events"], 1)
            self.assertEqual(second["new_events"], 0)
            saved = json.loads((state_dir / "state.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["repositories"]["example/public"]["last_seen_commit_sha"], "abc")
            lines = (state_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 1)

    def test_private_repository_stays_disabled_by_default(self):
        config = {
            "schema_version": 1,
            "repositories": [{"full_name": "example/private", "visibility": "private", "enabled": True}],
            "private_repository_ingestion": {"enabled": False, "require_explicit_allowlist": True},
        }
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "repositories.json"
            cfg.write_text(json.dumps(config), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "Private repository ingestion is disabled"):
                ingestion.run_ingestion(cfg, Path(tmp) / "state", api_get=lambda *_: [])


if __name__ == "__main__":
    unittest.main()

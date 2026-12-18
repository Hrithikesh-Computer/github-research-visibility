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


    def test_public_repository_reads_never_receive_private_read_token(self):
        headers = ingestion.api_headers_for_repo(
            {"full_name": "example/public", "visibility": "public"},
            read_token="private-token-must-not-leak",
        )
        self.assertNotIn("Authorization", headers)

    def test_private_repository_reads_require_and_use_dedicated_token(self):
        repo = {"full_name": "example/private", "visibility": "private"}
        with self.assertRaisesRegex(RuntimeError, "GITHUB_REPOSITORY_READ_TOKEN"):
            ingestion.api_headers_for_repo(repo)
        headers = ingestion.api_headers_for_repo(repo, read_token="private-token")
        self.assertEqual(headers["Authorization"], "Bearer private-token")

    def test_malformed_existing_event_log_fails_before_collection(self):
        config = {
            "schema_version": 1,
            "repositories": [{"full_name": "example/public", "visibility": "public", "enabled": True}],
            "private_repository_ingestion": {"enabled": False},
        }
        class UnexpectedCollector:
            def __init__(self, *args, **kwargs): pass
            def collect_repository(self, *args, **kwargs):
                raise AssertionError("collector must not run with malformed prior state")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = root / "repositories.json"
            cfg.write_text(json.dumps(config), encoding="utf-8")
            state_dir = root / "state"
            state_dir.mkdir()
            (state_dir / "events.jsonl").write_text("\n".join(['{"event_id": "ok"}', "{broken", ""]), encoding="utf-8")
            with patch.object(ingestion, "GitHubEventCollector", UnexpectedCollector):
                with self.assertRaisesRegex(RuntimeError, "Malformed event JSON"):
                    ingestion.run_ingestion(cfg, state_dir, api_get=lambda *_: [])
            self.assertFalse((state_dir / "state.json").exists())

    def test_failed_repository_scan_does_not_persist_partial_state(self):
        config = {
            "schema_version": 1,
            "repositories": [
                {"full_name": "example/first", "visibility": "public", "enabled": True},
                {"full_name": "example/second", "visibility": "public", "enabled": True},
            ],
            "private_repository_ingestion": {"enabled": False},
        }
        event = {"event_id": "commit:partial", "event_type": "commit"}
        class FailingCollector:
            def __init__(self, *args, **kwargs): pass
            def collect_repository(self, repo, previous):
                if repo["full_name"] == "example/second":
                    raise RuntimeError("simulated API failure")
                return [event], {"last_seen_commit_sha": "partial"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = root / "repositories.json"
            cfg.write_text(json.dumps(config), encoding="utf-8")
            state_dir = root / "state"
            with patch.object(ingestion, "GitHubEventCollector", FailingCollector):
                with self.assertRaisesRegex(RuntimeError, "simulated API failure"):
                    ingestion.run_ingestion(cfg, state_dir, api_get=lambda *_: [])
            self.assertFalse((state_dir / "state.json").exists())
            self.assertFalse((state_dir / "events.jsonl").exists())

    def test_non_object_event_json_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "events.jsonl"
            path.write_text("[]", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "JSON object"):
                ingestion.load_event_ids(path)

    def test_malformed_repository_checkpoint_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp)
            (state_dir / "state.json").write_text(
                json.dumps({"schema_version": 1, "repositories": {"example/public": []}}),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(RuntimeError, "Malformed repository checkpoint"):
                ingestion.load_state(state_dir)

    def test_symlinked_event_log_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "real.jsonl"
            target.write_text("", encoding="utf-8")
            link = root / "events.jsonl"
            try:
                link.symlink_to(target)
            except OSError as exc:
                # Creating symlinks on Windows may require Developer Mode or SeCreateSymbolicLinkPrivilege.
                if getattr(exc, "winerror", None) == 1314 or exc.errno in (1, 13):
                    self.skipTest("Symlink creation is not permitted for this Windows runner account.")
                raise
            with self.assertRaisesRegex(RuntimeError, "must not be a symlink"):
                ingestion.load_event_ids(link)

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


    def test_failed_scan_preserves_existing_checkpoint_and_event_log(self):
        config = {
            "schema_version": 1,
            "repositories": [{"full_name": "example/public", "visibility": "public", "enabled": True}],
            "private_repository_ingestion": {"enabled": False},
        }
        class FailingCollector:
            def __init__(self, *args, **kwargs): pass
            def collect_repository(self, *args, **kwargs):
                raise RuntimeError("temporary GitHub API failure")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = root / "repositories.json"
            cfg.write_text(json.dumps(config), encoding="utf-8")
            state_dir = root / "state"
            state_dir.mkdir()
            original_state = {
                "schema_version": 1,
                "repositories": {"example/public": {"last_seen_commit_sha": "known-good"}},
            }
            original_events = '{"event_id":"existing-event"}\n'
            (state_dir / "state.json").write_text(json.dumps(original_state), encoding="utf-8")
            (state_dir / "events.jsonl").write_text(original_events, encoding="utf-8")
            with patch.object(ingestion, "GitHubEventCollector", FailingCollector):
                with self.assertRaisesRegex(RuntimeError, "temporary GitHub API failure"):
                    ingestion.run_ingestion(cfg, state_dir, api_get=lambda *_: [])
            self.assertEqual(json.loads((state_dir / "state.json").read_text(encoding="utf-8")), original_state)
            self.assertEqual((state_dir / "events.jsonl").read_text(encoding="utf-8"), original_events)


    def test_successful_run_writes_run_id_and_per_repository_health_summary(self):
        config = {
            "schema_version": 1,
            "repositories": [{"full_name": "example/public", "visibility": "public", "enabled": True}],
            "private_repository_ingestion": {"enabled": False},
        }
        class Collector:
            def __init__(self, *args, **kwargs): pass
            def collect_repository(self, repo, previous):
                return [], {
                    "last_successful_poll_at": "2026-01-01T00:00:00Z",
                    "last_seen_commit_sha": "abc",
                    "commit_scan_truncated": True,
                    "activity_scan_truncated": {"issue": False},
                }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = root / "repositories.json"
            cfg.write_text(json.dumps(config), encoding="utf-8")
            state_dir = root / "state"
            with patch.object(ingestion, "GitHubEventCollector", Collector):
                result = ingestion.run_ingestion(
                    cfg, state_dir, api_get=lambda *_: [],
                    clock=lambda: ingestion.parse_time("2026-01-01T00:00:00Z"),
                )
            report_path = state_dir / "operations" / "last_ingestion_run.json"
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertTrue(report["run_id"])
            self.assertEqual(report["status"], "success")
            self.assertTrue(report["checkpoint_committed"])
            self.assertTrue(report["event_log_committed"])
            self.assertEqual(report["repositories"][0]["repository"], "example/public")
            self.assertTrue(report["repositories"][0]["commit_scan_truncated"])
            self.assertEqual(result["new_events"], 0)

    def test_failed_run_writes_failure_summary_without_committing_checkpoints(self):
        config = {
            "schema_version": 1,
            "repositories": [{"full_name": "example/public", "visibility": "public", "enabled": True}],
            "private_repository_ingestion": {"enabled": False},
        }
        class FailingCollector:
            def __init__(self, *args, **kwargs): pass
            def collect_repository(self, repo, previous):
                raise RuntimeError("simulated collection failure")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = root / "repositories.json"
            cfg.write_text(json.dumps(config), encoding="utf-8")
            state_dir = root / "state"
            with patch.object(ingestion, "GitHubEventCollector", FailingCollector):
                with self.assertRaisesRegex(RuntimeError, "simulated collection failure"):
                    ingestion.run_ingestion(cfg, state_dir, api_get=lambda *_: [])
            report = json.loads((state_dir / "operations" / "last_ingestion_run.json").read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "failed")
            self.assertFalse(report["checkpoint_committed"])
            self.assertFalse(report["event_log_committed"])
            self.assertFalse((state_dir / "state.json").exists())
            self.assertFalse((state_dir / "events.jsonl").exists())


if __name__ == "__main__":
    unittest.main()

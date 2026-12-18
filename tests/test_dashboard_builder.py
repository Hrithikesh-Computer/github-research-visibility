import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("dashboard_builder", ROOT / "dashboard" / "build_dashboard.py")
BUILDER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILDER)


class DashboardBuilderTests(unittest.TestCase):
    def write_json(self, path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value), encoding="utf-8")

    def write_jsonl(self, path, rows):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    def fixture(self, root):
        repo = "owner/public-project"
        private = "owner/private-project"
        registry = root / "repositories.json"
        state = root / "state"
        output = root / "site"
        self.write_json(registry, {"schema_version": 1, "repositories": [
            {"full_name": repo, "visibility": "public", "enabled": True, "purpose": "Public project"},
            {"full_name": private, "visibility": "private", "enabled": True, "purpose": "Private project"}
        ]})
        change = {
            "id": "change-1", "repository": {"full_name": repo, "visibility": "public"},
            "observed_at": "2026-12-18T10:00:00Z", "category": "architecture",
            "observations": [{"text": "A public change"}], "evidence_ids": ["ev-1"],
            "source": {"url": "https://github.com/owner/public-project/commit/abc"}
        }
        private_change = {
            "id": "private-change", "repository": {"full_name": private, "visibility": "private"},
            "observed_at": "2026-12-18T11:00:00Z", "category": "security",
            "observations": [{"text": "Private change"}], "evidence_ids": ["private-ev"],
            "source": {"url": "https://github.com/owner/private-project/commit/def"}
        }
        self.write_jsonl(state / "knowledge_projects.jsonl", [
            {"project_id": "project-1", "repository": repo, "name": "Public Project", "description": "Public"},
            {"project_id": "private-1", "repository": private, "name": "Private Project", "description": "Private"}
        ])
        self.write_jsonl(state / "engineering_changes.jsonl", [change, private_change])
        self.write_jsonl(state / "events.jsonl", [])
        self.write_jsonl(state / "milestones.jsonl", [])
        self.write_jsonl(state / "knowledge_topics.jsonl", [{"topic_id": "topic-1", "name": "Agent reliability"}])
        self.write_jsonl(state / "knowledge_links.jsonl", [])
        self.write_jsonl(state / "evidence.jsonl", [{
            "id": "ev-1", "evidence_type": "commit", "verification_status": "observed",
            "excerpt": "Public evidence", "source_ref": "commit abc",
            "source_url": "https://github.com/owner/public-project/commit/abc"
        }, {
            "id": "private-ev", "evidence_type": "commit", "verification_status": "observed",
            "excerpt": "Private evidence", "source_ref": "private commit",
            "source_url": "https://github.com/owner/private-project/commit/def"
        }])
        return registry, state, output

    def test_dashboard_includes_only_enabled_public_repositories(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry, state, output = self.fixture(Path(tmp))
            data = BUILDER.build(registry, state, output)
            self.assertEqual(data["pipeline"]["repository_count"], 1)
            self.assertEqual(data["pipeline"]["engineering_change_count"], 1)
            self.assertEqual(data["projects"][0]["repository"], "owner/public-project")
            self.assertNotIn("Private Project", json.dumps(data))
            self.assertTrue((output / "index.html").is_file())
            self.assertTrue((output / "app.js").is_file())
            self.assertTrue((output / "styles.css").is_file())
            self.assertTrue((output / "data.json").is_file())

    def test_missing_optional_ledgers_produce_empty_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            registry = root / "repositories.json"
            state = root / "state"
            output = root / "site"
            self.write_json(registry, {"schema_version": 1, "repositories": [
                {"full_name": "owner/repo", "visibility": "public", "enabled": True}
            ]})
            data = BUILDER.build(registry, state, output)
            self.assertEqual(data["pipeline"]["engineering_change_count"], 0)
            self.assertEqual(data["content_assets"], [])
            self.assertEqual(data["media_assets"], [])

    def test_malformed_jsonl_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.jsonl"
            path.write_text("{not json}\n", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "Malformed JSONL"):
                BUILDER.read_jsonl(path)

    def test_unconfigured_repository_change_is_excluded(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry, state, output = self.fixture(Path(tmp))
            self.write_jsonl(state / "engineering_changes.jsonl", [{
                "id": "unknown", "repository": {"full_name": "someone/else", "visibility": "public"},
                "observed_at": "2026-12-18T10:00:00Z", "evidence_ids": [],
                "observations": [], "source": {}
            }])
            data = BUILDER.build(registry, state, output)
            self.assertEqual(data["pipeline"]["engineering_change_count"], 0)


    def test_dashboard_exposes_sanitized_ingestion_health(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry, state, output = self.fixture(Path(tmp))
            report = {
                "schema_version": 1, "run_id": "run-123", "status": "success",
                "started_at": "2026-12-18T10:00:00Z", "finished_at": "2026-12-18T10:01:00Z",
                "repositories_scanned": 1, "new_events": 2,
                "checkpoint_committed": True, "event_log_committed": True,
                "repositories": [{
                    "repository": "owner/public-project", "status": "success",
                    "events_observed": 3, "new_events": 2,
                    "commit_scan_truncated": True,
                    "activity_scan_truncated": {"issues": False},
                    "error": "must not be exposed",
                }],
                "secret": "must not be exposed",
            }
            self.write_json(state / "operations" / "last_ingestion_run.json", report)
            data = BUILDER.build(registry, state, output)
            self.assertEqual(data["ingestion_health"]["run_id"], "run-123")
            self.assertEqual(data["ingestion_health"]["repositories"][0]["repository"], "owner/public-project")
            self.assertNotIn("secret", json.dumps(data["ingestion_health"]))
            self.assertNotIn("must not be exposed", json.dumps(data["ingestion_health"]))
            self.assertTrue(data["ingestion_health"]["repositories"][0]["commit_scan_truncated"])

    def test_dashboard_exposes_only_sanitized_ingestion_history_for_public_repositories(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry, state, output = self.fixture(Path(tmp))
            self.write_jsonl(state / "operations" / "ingestion_runs.jsonl", [
                {"run_id": "public-run", "status": "failed", "started_at": "2026-12-18T10:00:00Z",
                 "repositories": [{"repository": "owner/public-project", "status": "failed", "error_type": "TimeoutError", "error": "secret"}],
                 "secret": "do not expose"},
                {"run_id": "private-run", "status": "success",
                 "repositories": [{"repository": "owner/private-project", "status": "success"}]}
            ])
            data = BUILDER.build(registry, state, output)
            history = data["ingestion_health"]["history"]
            self.assertEqual(len(history), 1)
            self.assertEqual(history[0]["run_id"], "public-run")
            self.assertEqual(history[0]["repositories"][0]["error_type"], "TimeoutError")
            self.assertNotIn("secret", json.dumps(history))
            self.assertNotIn("do not expose", json.dumps(history))


    def test_dashboard_aggregates_sanitized_operational_timeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry, state, output = self.fixture(Path(tmp))
            operations = state / "operations"
            self.write_jsonl(operations / "ingestion_runs.jsonl", [
                {"run_id": "run-public", "status": "success", "started_at": "2026-12-18T10:00:00Z",
                 "finished_at": "2026-12-18T10:01:00Z", "repositories_scanned": 1, "new_events": 2,
                 "repositories": [{"repository": "owner/public-project", "status": "success"}]}
            ])
            self.write_json(operations / "integrity_report.json", {
                "status": "healthy", "generated_at": "2026-12-18T10:02:00Z",
                "summary": {"errors": 0, "warnings": 0}
            })
            self.write_json(operations / "recovery_drill.json", {
                "status": "passed", "completed_at": "2026-12-18T10:03:00Z",
                "source_file_count": 4, "restored_file_count": 4,
                "backup_verified": True, "file_hashes_match": True,
                "restored_integrity_status": "healthy"
            })
            self.write_jsonl(state / "content" / "approval_events.jsonl", [
                {"asset_kind": "content", "asset_id": "asset-public", "occurred_at": "2026-12-18T10:04:00Z",
                 "action": "approve", "from_state": "in_review", "to_state": "approved",
                 "reviewer": "reviewer", "notes": "private notes must not appear"}
            ])
            data = BUILDER.build(registry, state, output)
            timeline = data["operational_timeline"]
            kinds = {row["type"] for row in timeline}
            self.assertEqual(kinds, {"ingestion", "integrity", "recovery"})
            self.assertTrue(all("private notes" not in json.dumps(row) for row in timeline))
            self.assertEqual(data["operational_summary"]["ingestion"], 1)
            self.assertEqual(data["operational_summary"]["recovery"], 1)

    def test_dashboard_excludes_ingestion_health_for_unconfigured_repositories(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry, state, output = self.fixture(Path(tmp))
            self.write_json(state / "operations" / "last_ingestion_run.json", {
                "schema_version": 1, "run_id": "run-private", "status": "success",
                "repositories": [
                    {"repository": "owner/private-project", "status": "success"},
                    {"repository": "unknown/repo", "status": "success"},
                ],
            })
            data = BUILDER.build(registry, state, output)
            self.assertEqual(data["ingestion_health"]["repositories"], [])


    def test_dashboard_exposes_sanitized_integrity_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry, state, output = self.fixture(Path(tmp))
            self.write_json(state / "operations" / "integrity_report.json", {
                "schema_version": 1, "status": "warning",
                "generated_at": "2026-12-18T12:00:00Z",
                "summary": {"errors": 0, "warnings": 1, "events": 3, "evidence_records": 2},
                "backup": {"checked": True, "verified": True, "file_count": 4},
                "findings": [
                    {"severity": "warning", "code": "stale_ingestion_run", "age_hours": 50},
                    {"severity": "error", "code": "secret_leak", "message": "do not expose"},
                ],
                "secret": "do not expose",
            })
            data = BUILDER.build(registry, state, output)
            self.assertEqual(data["integrity"]["status"], "warning")
            self.assertEqual(len(data["integrity"]["findings"]), 1)
            self.assertEqual(data["integrity"]["findings"][0]["code"], "stale_ingestion_run")
            self.assertNotIn("secret", json.dumps(data["integrity"]))
            self.assertNotIn("do not expose", json.dumps(data["integrity"]))


if __name__ == "__main__":
    unittest.main()

import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from scripts.audit_ingestion_integrity import audit


class IngestionIntegrityAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.state = self.root / "state"
        self.state.mkdir()
        self.registry = self.root / "repositories.json"
        self.registry.write_text(json.dumps({
            "schema_version": 1,
            "repositories": [
                {"full_name": "owner/public", "visibility": "public", "enabled": True},
                {"full_name": "owner/private", "visibility": "private", "enabled": True},
            ],
        }), encoding="utf-8")
        self.now = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)

    def tearDown(self):
        self.tmp.cleanup()

    def write_json(self, name, value):
        target = self.state / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(value), encoding="utf-8")

    def write_jsonl(self, name, rows):
        (self.state / name).write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    def base_state(self):
        self.write_json("state.json", {"schema_version": 1, "repositories": {
            "owner/public": {"last_seen_commit_sha": "abc"}
        }})
        self.write_jsonl("events.jsonl", [{"event_id": "evt-1", "repository": "owner/public"}])
        self.write_jsonl("evidence.jsonl", [{"id": "ev-1"}])
        self.write_jsonl("engineering_changes.jsonl", [{"evidence_ids": ["ev-1"]}])
        self.write_jsonl("milestones.jsonl", [])
        self.write_json("operations/last_ingestion_run.json", {
            "status": "success", "finished_at": "2026-12-18T11:00:00Z"
        })

    def test_healthy_state_returns_healthy(self):
        self.base_state()
        result = audit(self.state, self.registry, now=self.now)
        self.assertEqual(result["status"], "healthy")
        self.assertEqual(result["summary"]["events"], 1)

    def test_duplicate_event_ids_are_errors(self):
        self.base_state()
        self.write_jsonl("events.jsonl", [
            {"event_id": "evt-1", "repository": "owner/public"},
            {"event_id": "evt-1", "repository": "owner/public"},
        ])
        result = audit(self.state, self.registry, now=self.now)
        self.assertEqual(result["status"], "failed")
        self.assertIn("duplicate_event_ids", [x["code"] for x in result["findings"]])

    def test_private_or_unknown_event_is_flagged(self):
        self.base_state()
        self.write_jsonl("events.jsonl", [{"event_id": "evt-x", "repository": "owner/private"}])
        result = audit(self.state, self.registry, now=self.now)
        self.assertIn("event_outside_public_allowlist", [x["code"] for x in result["findings"]])

    def test_missing_evidence_reference_is_flagged(self):
        self.base_state()
        self.write_jsonl("engineering_changes.jsonl", [{"evidence_ids": ["missing"]}])
        result = audit(self.state, self.registry, now=self.now)
        self.assertIn("missing_evidence_references", [x["code"] for x in result["findings"]])

    def test_stale_run_is_warning(self):
        self.base_state()
        self.write_json("operations/last_ingestion_run.json", {
            "status": "success", "finished_at": "2026-12-15T00:00:00Z"
        })
        result = audit(self.state, self.registry, now=self.now, stale_after_hours=48)
        self.assertEqual(result["status"], "warning")
        self.assertIn("stale_ingestion_run", [x["code"] for x in result["findings"]])


if __name__ == "__main__":
    unittest.main()

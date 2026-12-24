import contextlib
import io
import json
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import engineering_handoffs as handoffs


class DurableHandoffQueueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.state = Path(self.temp.name)
        (self.state / "events.jsonl").write_text('{"event_id":"event-1"}\n', encoding="utf-8")
        (self.state / "evidence.jsonl").write_text("", encoding="utf-8")
        self.revision = "a" * 40

    def tearDown(self):
        self.temp.cleanup()

    def create(self, correlation_id):
        args = Namespace(
            state_dir=str(self.state),
            handoff_type="evidence",
            producer="github-ingestion",
            consumer="engineering-analysis",
            payload_ref="events.jsonl",
            source_state_revision=self.revision,
            correlation_id=correlation_id,
            ttl_hours=36,
            attempt=1,
            retry_of=None,
            include_all_evidence=False,
        )
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            handoffs.create_handoff(args)
        return json.loads(output.getvalue())["handoff_id"]

    def next_item(self):
        args = Namespace(
            state_dir=str(self.state),
            consumer="engineering-analysis",
            handoff_type="evidence",
            expected_payload_ref="events.jsonl",
            expected_producer="github-ingestion",
        )
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            handoffs.validate_next(args)
        return json.loads(output.getvalue())

    def claim(self):
        args = Namespace(
            state_dir=str(self.state),
            consumer="engineering-analysis",
            handoff_type="evidence",
            expected_payload_ref="events.jsonl",
            expected_producer="github-ingestion",
            lease_owner="test-run",
            lease_seconds=3600,
        )
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            handoffs.claim_next(args)
        return json.loads(output.getvalue())

    def transition(self, handoff_id, expected, target, lease=None):
        args = Namespace(
            state_dir=str(self.state),
            handoff_id=handoff_id,
            expected_status=expected,
            to_status=target,
            failure_code=None,
            lease_owner=lease["lease_owner"] if lease else None,
            lease_generation=lease["lease_generation"] if lease else None,
        )
        with contextlib.redirect_stdout(io.StringIO()):
            handoffs.transition_handoff(args)

    def test_fifo_selects_oldest_pending_and_skips_completed(self):
        first = self.create("run-1")
        second = self.create("run-2")
        selected = self.next_item()
        self.assertTrue(selected["has_work"])
        self.assertEqual(selected["handoff_id"], first)
        lease = self.claim()
        self.transition(first, "accepted", "completed", lease=lease)
        selected = self.next_item()
        self.assertTrue(selected["has_work"])
        self.assertEqual(selected["handoff_id"], second)

    def test_queue_stats_reports_pending_and_terminal_records(self):
        completed = self.create("run-completed")
        pending = self.create("run-pending")
        lease = self.claim()
        self.transition(completed, "accepted", "completed", lease=lease)
        args = Namespace(state_dir=str(self.state))
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            handoffs.queue_stats(args)
        stats = json.loads(output.getvalue())
        self.assertEqual(stats["total_records"], 2)
        self.assertEqual(stats["pending_count"], 1)
        self.assertEqual(stats["counts"]["engineering-analysis:evidence:proposed"], 1)
        self.assertEqual(stats["counts"]["engineering-analysis:evidence:completed"], 1)
        self.assertIsNotNone(stats["oldest_pending_age_seconds"])

    def test_empty_queue_is_successful_no_work_result(self):
        result = self.next_item()
        self.assertTrue(result["valid"])
        self.assertFalse(result["has_work"])
        self.assertEqual(result["reason"], "queue_empty")

    def test_failed_handoff_is_not_silently_retried(self):
        handoff_id = self.create("run-1")
        args = Namespace(
            state_dir=str(self.state),
            handoff_id=handoff_id,
            expected_status="proposed",
            to_status="failed",
            failure_code="consumer_error",
        )
        with contextlib.redirect_stdout(io.StringIO()):
            handoffs.transition_handoff(args)
        result = self.next_item()
        self.assertFalse(result["has_work"])

    def test_expired_oldest_item_does_not_block_newer_work(self):
        expired = self.create("run-expired")
        expired_path = self.state / "operations" / "handoffs" / f"{expired}.json"
        record = json.loads(expired_path.read_text(encoding="utf-8"))
        record["created_at"] = "2020-01-01T00:00:00Z"
        record["expires_at"] = "2020-01-02T00:00:00Z"
        expired_path.write_text(json.dumps(record), encoding="utf-8")
        newer = self.create("run-newer")
        selected = self.next_item()
        self.assertTrue(selected["has_work"])
        self.assertEqual(selected["handoff_id"], newer)

    def test_queue_rejects_tampered_payload(self):
        self.create("run-1")
        (self.state / "events.jsonl").write_text('{"event_id":"changed"}\n', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "Payload digest mismatch"):
            self.next_item()

    def test_queue_rejects_untrusted_producer(self):
        handoff_id = self.create("run-1")
        path = self.state / "operations" / "handoffs" / f"{handoff_id}.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        record["producer"] = "untrusted-producer"
        path.write_text(json.dumps(record), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "producer"):
            self.next_item()


if __name__ == "__main__":
    unittest.main()

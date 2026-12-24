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


class EngineeringHandoffRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.state = Path(self.temp.name)
        (self.state / "events.jsonl").write_text('{"event_id":"event-1"}\n', encoding="utf-8")
        (self.state / "engineering_changes.jsonl").write_text('{"id":"change-1"}\n', encoding="utf-8")
        (self.state / "evidence.jsonl").write_text(
            '{"id":"evidence-1"}\n{"id":"evidence-2"}\n', encoding="utf-8"
        )
        self.revision = "a" * 40

    def tearDown(self):
        self.temp.cleanup()

    def create(self, **overrides):
        args = {
            "state_dir": str(self.state),
            "handoff_type": "evidence",
            "producer": "github-ingestion",
            "consumer": "engineering-analysis",
            "payload_ref": "events.jsonl",
            "source_state_revision": self.revision,
            "correlation_id": "workflow-run-123",
            "ttl_hours": 36,
            "attempt": 1,
            "retry_of": None,
            "include_all_evidence": False,
            "snapshot_payload": False,
        }
        args.update(overrides)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            handoffs.create_handoff(Namespace(**args))
        return json.loads(output.getvalue())

    def validate(self, **overrides):
        args = {
            "state_dir": str(self.state),
            "consumer": "engineering-analysis",
            "handoff_type": "evidence",
            "expected_payload_ref": "events.jsonl",
            "expected_producer": "github-ingestion",
            "expected_payload_prefix": None,
        }
        args.update(overrides)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            handoffs.validate_latest(Namespace(**args))
        return json.loads(output.getvalue())


    def test_schema_validation_error_names_v2_contract(self):
        with self.assertRaisesRegex(ValueError, "engineering_handoff.v2 invalid"):
            handoffs.validate_schema({
                "contract_id": "engineering_handoff.v2",
                "schema_version": 99,
            })

    def test_create_and_validate_handoff_with_payload_integrity(self):
        created = self.create()
        self.assertTrue(created["created"])
        validated = self.validate()
        self.assertTrue(validated["valid"])
        self.assertEqual(validated["handoff_id"], created["handoff_id"])
        self.assertEqual(validated["source_state_revision"], self.revision)
        self.assertEqual(validated["evidence_count"], 0)

    def test_snapshot_payload_is_immutable_after_source_changes(self):
        created = self.create(snapshot_payload=True)
        record = self.read_handoff(created["handoff_id"])
        payload_ref = record["payload_ref"]
        self.assertTrue(payload_ref.startswith("operations/payloads/events-"))
        snapshot = self.state / payload_ref
        original_digest = handoffs.digest(snapshot)
        self.assertEqual(original_digest, record["payload_sha256"])

        (self.state / "events.jsonl").write_text(
            '{"event_id":"new-ingestion-run"}\\n', encoding="utf-8"
        )
        validated = self.validate(
            expected_payload_ref=None,
            expected_payload_prefix="operations/payloads/events-",
        )
        self.assertTrue(validated["valid"])
        self.assertEqual(validated["payload_sha256"], original_digest)
        self.assertEqual(handoffs.digest(snapshot), original_digest)

    def test_expected_payload_prefix_rejects_other_namespaces(self):
        self.create(snapshot_payload=True)
        with self.assertRaisesRegex(ValueError, "expected snapshot namespace"):
            self.validate(
                expected_payload_ref=None,
                expected_payload_prefix="operations/payloads/engineering_changes-",
            )

    def test_create_is_idempotent_for_same_source_and_correlation(self):
        first = self.create()
        second = self.create()
        self.assertTrue(first["created"])
        self.assertFalse(second["created"])
        self.assertEqual(first["handoff_id"], second["handoff_id"])

    def test_payload_tampering_is_rejected(self):
        self.create()
        (self.state / "events.jsonl").write_text('{"event_id":"tampered"}\n', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "digest mismatch"):
            self.validate()

    def test_payload_path_traversal_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "normalized relative path"):
            self.create(payload_ref="../outside.json")

    def test_evidence_references_are_checked(self):
        self.create(include_all_evidence=True)
        (self.state / "evidence.jsonl").write_text('{"id":"evidence-1"}\n', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "missing evidence"):
            self.validate()

    def test_wrong_consumer_cannot_reuse_handoff(self):
        self.create()
        with self.assertRaisesRegex(ValueError, "No evidence hand-off"):
            self.validate(consumer="unrelated-stage")

    def test_workflow_stages_validate_and_emit_expected_handoffs(self):
        root = Path(__file__).resolve().parents[1]
        ingestion = (root / ".github/workflows/persistent-ingestion.yml").read_text(encoding="utf-8")
        analysis = (root / ".github/workflows/engineering-analysis.yml").read_text(encoding="utf-8")
        knowledge = (root / ".github/workflows/engineering-knowledge.yml").read_text(encoding="utf-8")
        self.assertIn("--handoff-type evidence", ingestion)
        self.assertIn("--snapshot-payload", ingestion)
        self.assertIn("--consumer engineering-analysis", analysis)
        self.assertIn("--handoff-type analysis", analysis)
        self.assertIn("--snapshot-payload", analysis)
        self.assertIn("--consumer engineering-knowledge", knowledge)
        self.assertIn("--expected-payload-prefix operations/payloads/engineering_changes-", knowledge)

    def test_expired_latest_handoff_is_rejected(self):
        created = self.create()
        handoff_path = self.state / "operations" / "handoffs" / (created["handoff_id"] + ".json")
        record = json.loads(handoff_path.read_text(encoding="utf-8"))
        record["created_at"] = "1999-12-31T00:00:00Z"
        record["expires_at"] = "2000-01-01T00:00:00Z"
        handoff_path.write_text(json.dumps(record), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "expired"):
            self.validate()

    def test_symlinked_payload_is_rejected(self):
        link = self.state / "linked-events.jsonl"
        try:
            link.symlink_to(self.state / "events.jsonl")
        except OSError as exc:
            self.skipTest(f"Symlink creation unavailable: {exc}")
        with self.assertRaisesRegex(ValueError, "symlink"):
            self.create(payload_ref="linked-events.jsonl")

    def test_untrusted_producer_is_rejected(self):
        self.create(producer="untrusted-stage")
        with self.assertRaisesRegex(ValueError, "producer"):
            self.validate()

    def test_failed_handoff_can_be_retried_as_a_new_attempt(self):
        created = self.create()
        transition = Namespace(
            state_dir=str(self.state), handoff_id=created["handoff_id"],
            expected_status="proposed", to_status="failed", failure_code="timeout",
        )
        with contextlib.redirect_stdout(io.StringIO()):
            handoffs.transition_handoff(transition)
        record = json.loads(
            (self.state / "operations" / "handoffs" / (created["handoff_id"] + ".json")).read_text(encoding="utf-8")
        )
        self.assertEqual(record["status"], "failed")
        self.assertEqual(record["failure_code"], "timeout")
        retry = self.create(correlation_id="workflow-run-124", attempt=2, retry_of=created["handoff_id"])
        retry_record = json.loads(
            (self.state / "operations" / "handoffs" / (retry["handoff_id"] + ".json")).read_text(encoding="utf-8")
        )
        self.assertEqual(retry_record["attempt"], 2)
        self.assertEqual(retry_record["retry_of"], created["handoff_id"])

    def test_handoff_lifecycle_requires_expected_status(self):
        created = self.create()
        transition = Namespace(
            state_dir=str(self.state), handoff_id=created["handoff_id"],
            expected_status="accepted", to_status="completed", failure_code=None,
        )
        with self.assertRaisesRegex(ValueError, "Stale hand-off status"):
            handoffs.transition_handoff(transition)

    def test_completion_requires_acceptance(self):
        created = self.create()
        transition = Namespace(
            state_dir=str(self.state), handoff_id=created["handoff_id"],
            expected_status="proposed", to_status="completed", failure_code=None,
        )
        with self.assertRaisesRegex(ValueError, "Invalid hand-off transition"):
            handoffs.transition_handoff(transition)


    def claim(self, lease_owner="run-123", **overrides):
        args = {
            "state_dir": str(self.state),
            "consumer": "engineering-analysis",
            "handoff_type": "evidence",
            "expected_payload_ref": "events.jsonl",
            "expected_producer": "github-ingestion",
            "lease_owner": lease_owner,
            "lease_seconds": 3600,
        }
        args.update(overrides)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            handoffs.claim_next(Namespace(**args))
        return json.loads(output.getvalue())

    def read_handoff(self, handoff_id):
        return json.loads((self.state / "operations" / "handoffs" / (handoff_id + ".json")).read_text(encoding="utf-8"))

    def test_claim_creates_expiring_lease_and_fences_other_worker(self):
        created = self.create()
        first = self.claim()
        self.assertTrue(first["has_work"])
        self.assertEqual(first["lease_generation"], 1)
        self.assertEqual(self.read_handoff(created["handoff_id"])["status"], "accepted")
        blocked = self.claim(lease_owner="run-456")
        self.assertFalse(blocked["has_work"])
        self.assertEqual(blocked["reason"], "queue_empty_or_leased")

    def test_expired_lease_is_reclaimed_with_new_generation(self):
        created = self.create()
        first = self.claim()
        path = self.state / "operations" / "handoffs" / (created["handoff_id"] + ".json")
        record = self.read_handoff(created["handoff_id"])
        record["lease_expires_at"] = "2000-01-01T00:00:00Z"
        path.write_text(json.dumps(record), encoding="utf-8")
        second = self.claim(lease_owner="run-456")
        self.assertTrue(second["has_work"])
        self.assertEqual(second["lease_generation"], 2)
        self.assertEqual(second["lease_owner"], "run-456")

    def test_stale_lease_owner_cannot_complete_reclaimed_work(self):
        created = self.create()
        first = self.claim()
        path = self.state / "operations" / "handoffs" / (created["handoff_id"] + ".json")
        record = self.read_handoff(created["handoff_id"])
        record["lease_expires_at"] = "2000-01-01T00:00:00Z"
        path.write_text(json.dumps(record), encoding="utf-8")
        second = self.claim(lease_owner="run-456")
        stale = Namespace(
            state_dir=str(self.state), handoff_id=created["handoff_id"],
            expected_status="accepted", to_status="completed", failure_code=None,
            lease_owner="run-123", lease_generation=first["lease_generation"],
        )
        with self.assertRaisesRegex(ValueError, "Lease owner mismatch|Lease generation mismatch"):
            handoffs.transition_handoff(stale)
        current = Namespace(
            state_dir=str(self.state), handoff_id=created["handoff_id"],
            expected_status="accepted", to_status="completed", failure_code=None,
            lease_owner="run-456", lease_generation=second["lease_generation"],
        )
        with contextlib.redirect_stdout(io.StringIO()):
            handoffs.transition_handoff(current)
        self.assertEqual(self.read_handoff(created["handoff_id"])["status"], "completed")

    def test_expired_legacy_accepted_handoff_is_recoverable(self):
        created = self.create()
        path = self.state / "operations" / "handoffs" / (created["handoff_id"] + ".json")
        record = self.read_handoff(created["handoff_id"])
        record["status"] = "accepted"
        record["updated_at"] = "2000-01-01T00:00:00Z"
        path.write_text(json.dumps(record), encoding="utf-8")
        claimed = self.claim()
        self.assertTrue(claimed["has_work"])
        self.assertEqual(claimed["lease_generation"], 1)


    def test_lease_attempt_limit_marks_abandoned_handoff_failed(self):
        created = self.create()
        self.claim()
        path = self.state / "operations" / "handoffs" / (created["handoff_id"] + ".json")
        record = self.read_handoff(created["handoff_id"])
        record["lease_generation"] = 3
        record["lease_expires_at"] = "2000-01-01T00:00:00Z"
        path.write_text(json.dumps(record), encoding="utf-8")
        result = self.claim(lease_owner="run-final")
        self.assertFalse(result["has_work"])
        self.assertEqual(result["reason"], "lease_attempt_limit_reached")
        failed = self.read_handoff(created["handoff_id"])
        self.assertEqual(failed["status"], "failed")
        self.assertEqual(failed["failure_code"], "timeout")

    def test_claim_rejects_empty_lease_owner(self):
        self.create()
        with self.assertRaisesRegex(ValueError, "lease_owner"):
            self.claim(lease_owner="")

    def test_invalid_git_revision_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Git SHA"):
            self.create(source_state_revision="not-a-revision")


if __name__ == "__main__":
    unittest.main()

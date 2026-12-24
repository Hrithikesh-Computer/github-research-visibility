import hashlib
import io
import json
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import engineering_handoffs
import repair_legacy_handoff_payloads as recovery


def make_tar(files):
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w:gz") as archive:
        for name, content in files.items():
            raw = content if isinstance(content, bytes) else content.encode("utf-8")
            info = tarfile.TarInfo(name)
            info.size = len(raw)
            archive.addfile(info, io.BytesIO(raw))
    return output.getvalue()


class LegacyHandoffRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.state = self.root / "state"
        self.artifacts = self.root / "artifacts"
        self.run_id = "123456789"
        self.handoff_id = "handoff-" + ("a" * 32)
        self.revision = "b" * 40
        self.original_payload = b'{"event_id":"immutable-original"}\n'
        self.payload_sha = hashlib.sha256(self.original_payload).hexdigest()

        handoff = {
            "schema_version": 2,
            "contract_id": "engineering_handoff.v2",
            "attempt": 1,
            "handoff_id": self.handoff_id,
            "correlation_id": self.run_id,
            "idempotency_key": "c" * 64,
            "handoff_type": "evidence",
            "producer": "github-ingestion",
            "consumer": "engineering-analysis",
            "created_at": "2026-12-24T10:00:00Z",
            "expires_at": "2026-12-25T22:00:00Z",
            "status": "proposed",
            "authority_ceiling": "L2_propose",
            "approval_required": False,
            "evidence_ids": [],
            "payload_ref": "events.jsonl",
            "payload_sha256": self.payload_sha,
            "source_state_revision": self.revision,
            "policy_ref": "governance_pending_gdi_validation",
            "notes": "Data hand-off only.",
        }
        self.record = handoff
        handoff_dir = self.state / "operations" / "handoffs"
        handoff_dir.mkdir(parents=True)
        (handoff_dir / f"{self.handoff_id}.json").write_text(
            json.dumps(handoff, indent=2) + "\n", encoding="utf-8"
        )
        self.state.mkdir(exist_ok=True)
        (self.state / "events.jsonl").write_text(
            '{"event_id":"later-mutated-source"}\n', encoding="utf-8"
        )

        inner = make_tar({
            "./events.jsonl": self.original_payload,
            f"./operations/handoffs/{self.handoff_id}.json": json.dumps(handoff),
        })
        self.transfer = make_tar({
            "state-base-revision.txt": self.revision + "\n",
            "ingestion-state.tar.gz": inner,
        })
        run_dir = self.artifacts / self.run_id
        run_dir.mkdir(parents=True)
        (run_dir / "transfer.tar.gz").write_bytes(self.transfer)
        self.migration = {
            "run_id": self.run_id,
            "handoff_id": self.handoff_id,
            "source_revision": self.revision,
            "sha256": self.payload_sha,
        }

    def tearDown(self):
        self.temp.cleanup()

    def test_recovers_original_payload_as_immutable_snapshot(self):
        result = recovery.repair_one(self.state, self.artifacts, self.migration)
        self.assertEqual(result["sha256"], self.payload_sha)
        self.assertTrue(result["payload_ref"].startswith("operations/payloads/events-"))
        snapshot = self.state / result["payload_ref"]
        self.assertEqual(snapshot.read_bytes(), self.original_payload)
        self.assertEqual(
            (self.state / "events.jsonl").read_text(encoding="utf-8"),
            '{"event_id":"later-mutated-source"}\n',
        )
        record_path = self.state / "operations" / "handoffs" / f"{self.handoff_id}.json"
        record = json.loads(record_path.read_text(encoding="utf-8"))
        self.assertEqual(record["payload_ref"], result["payload_ref"])
        self.assertEqual(recovery.verify_all_handoffs(self.state), 1)

    def test_wrong_digest_does_not_modify_private_state(self):
        record_path = self.state / "operations" / "handoffs" / f"{self.handoff_id}.json"
        before = record_path.read_bytes()
        bad = dict(self.migration)
        bad["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "artifact hand-off digest is inconsistent"):
            recovery.repair_one(self.state, self.artifacts, bad)
        self.assertEqual(record_path.read_bytes(), before)
        self.assertFalse((self.state / "operations" / "payloads").exists())

    def test_wrong_source_revision_does_not_modify_private_state(self):
        record_path = self.state / "operations" / "handoffs" / f"{self.handoff_id}.json"
        before = record_path.read_bytes()
        bad = dict(self.migration)
        bad["source_revision"] = "d" * 40
        with self.assertRaisesRegex(ValueError, "source revision does not match"):
            recovery.repair_one(self.state, self.artifacts, bad)
        self.assertEqual(record_path.read_bytes(), before)
        self.assertFalse((self.state / "operations" / "payloads").exists())


if __name__ == "__main__":
    unittest.main()

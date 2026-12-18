import json
import tempfile
import unittest
from pathlib import Path

from scripts.verify_ingestion_recovery import run_drill


class RecoveryDrillTests(unittest.TestCase):
    def test_backup_restore_and_integrity_are_verified_without_mutating_source(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            state = root / "state"
            state.mkdir()
            (state / "state.json").write_text(json.dumps({
                "schema_version": 1, "repositories": {}
            }), encoding="utf-8")
            (state / "events.jsonl").write_text("", encoding="utf-8")
            (state / "evidence.jsonl").write_text("", encoding="utf-8")
            (state / "engineering_changes.jsonl").write_text("", encoding="utf-8")
            (state / "milestones.jsonl").write_text("", encoding="utf-8")
            registry = root / "repositories.json"
            registry.write_text(json.dumps({
                "schema_version": 1,
                "repositories": [{"full_name": "owner/public", "visibility": "public", "enabled": True}]
            }), encoding="utf-8")
            before = {p.relative_to(state).as_posix(): p.read_bytes() for p in state.rglob("*") if p.is_file()}
            result = run_drill(state, registry)
            after = {p.relative_to(state).as_posix(): p.read_bytes() for p in state.rglob("*") if p.is_file()}
            self.assertEqual(result["status"], "passed")
            self.assertTrue(result["backup_verified"])
            self.assertTrue(result["file_hashes_match"])
            self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()

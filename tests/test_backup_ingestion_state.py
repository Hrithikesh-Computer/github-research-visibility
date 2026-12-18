import json
import tempfile
import unittest
from pathlib import Path

from scripts.backup_ingestion_state import create_backup, verify_backup, restore_backup


class BackupTests(unittest.TestCase):
    def test_create_verify_and_restore_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "state"
            source.mkdir()
            (source / "events.jsonl").write_text('{"id":"evt-1"}\n', encoding="utf-8")
            (source / "nested").mkdir()
            (source / "nested" / "cursor.json").write_text('{"cursor":4}', encoding="utf-8")
            archive = root / "backup.tar.gz"
            restored = root / "restored"
            manifest = create_backup(source, archive)
            self.assertEqual(manifest["file_count"], 2)
            self.assertTrue(verify_backup(archive)["verified"])
            result = restore_backup(archive, restored)
            self.assertTrue(result["restored"])
            self.assertEqual((restored / "events.jsonl").read_text(), '{"id":"evt-1"}\n')
            self.assertEqual((restored / "nested" / "cursor.json").read_text(), '{"cursor":4}')

    def test_rejects_nonempty_restore_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "state"
            source.mkdir()
            (source / "x").write_text("x")
            archive = root / "backup.tar.gz"
            create_backup(source, archive)
            target = root / "target"
            target.mkdir()
            (target / "keep").write_text("keep")
            with self.assertRaises(ValueError):
                restore_backup(archive, target)


if __name__ == "__main__":
    unittest.main()

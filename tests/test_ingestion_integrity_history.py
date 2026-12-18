import json
import tempfile
import unittest
from pathlib import Path

from scripts.audit_ingestion_integrity import write_report_files


class IntegrityHistoryTests(unittest.TestCase):
    def test_reports_are_archived_without_overwriting_prior_runs(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            latest = root / "integrity_report.json"
            history = root / "history"
            first = {"generated_at": "2026-12-18T10:00:00+00:00", "status": "healthy", "summary": {}}
            second = {"generated_at": "2026-12-18T11:00:00+00:00", "status": "warning", "summary": {}}

            first_paths = write_report_files(first, latest, history)
            second_paths = write_report_files(second, latest, history)

            self.assertNotEqual(first_paths["history"], second_paths["history"])
            self.assertTrue(Path(first_paths["history"]).exists())
            self.assertTrue(Path(second_paths["history"]).exists())
            self.assertEqual(json.loads(latest.read_text(encoding="utf-8")), second)
            self.assertEqual(json.loads(Path(first_paths["history"]).read_text(encoding="utf-8")), first)


if __name__ == "__main__":
    unittest.main()

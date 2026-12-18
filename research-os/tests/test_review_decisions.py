import json
import tempfile
import unittest
from pathlib import Path

from research_os.engine.review_decisions import ReviewDecisionError, ingest_review_export

SOURCE = "src-0123456789abcdef01234567"
PDF_SHA = "a" * 64
CANDIDATE = "btc-0123456789abcdef01234567"

def fixtures():
    manifest = {"source_id": SOURCE, "pdf_sha256": PDF_SHA, "pages": [{"page_number": 4}]}
    candidates = [{"candidate_id": CANDIDATE, "source_id": SOURCE, "page_number": 4, "raw_row_text": "Model X accuracy 81.2"}]
    export = {"schema_version": 1, "source_id": SOURCE, "pdf_sha256": PDF_SHA, "decisions": [{
        "candidate_id": CANDIDATE, "source_id": SOURCE, "page_number": 4,
        "status": "approved", "reviewer": "reviewer-1", "notes": "Checked row and column alignment against page 4.",
        "reviewed_at": "2026-12-18T10:00:00Z"
    }]}
    return manifest, candidates, export

class ReviewDecisionTests(unittest.TestCase):
    def test_ingests_valid_decision(self):
        with tempfile.TemporaryDirectory() as tmp:
            m, c, e = fixtures()
            result = ingest_review_export(e, m, c, Path(tmp) / "decisions.jsonl")
            self.assertEqual(result["accepted"], 1)
            row = json.loads((Path(tmp) / "decisions.jsonl").read_text().strip())
            self.assertEqual(row["scientific_validation"], "not_established")

    def test_idempotent_repeat_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            m, c, e = fixtures()
            path = Path(tmp) / "decisions.jsonl"
            ingest_review_export(e, m, c, path)
            result = ingest_review_export(e, m, c, path)
            self.assertEqual(result["accepted"], 0)
            self.assertEqual(result["idempotent_skips"], 1)

    def test_rejects_checksum_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            m, c, e = fixtures()
            e["pdf_sha256"] = "b" * 64
            with self.assertRaisesRegex(ReviewDecisionError, "checksum"):
                ingest_review_export(e, m, c, Path(tmp) / "ledger.jsonl")

    def test_rejects_unknown_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            m, c, e = fixtures()
            e["decisions"][0]["candidate_id"] = "btc-ffffffffffffffffffffffff"
            with self.assertRaisesRegex(ReviewDecisionError, "not present"):
                ingest_review_export(e, m, c, Path(tmp) / "ledger.jsonl")

    def test_rejects_conflicting_decision(self):
        with tempfile.TemporaryDirectory() as tmp:
            m, c, e = fixtures()
            path = Path(tmp) / "ledger.jsonl"
            ingest_review_export(e, m, c, path)
            changed = json.loads(json.dumps(e))
            changed["decisions"][0]["status"] = "rejected"
            with self.assertRaisesRegex(ReviewDecisionError, "Conflicting prior"):
                ingest_review_export(changed, m, c, path)

    def test_requires_reviewer_and_rationale(self):
        with tempfile.TemporaryDirectory() as tmp:
            m, c, e = fixtures()
            e["decisions"][0]["notes"] = " "
            with self.assertRaisesRegex(ReviewDecisionError, "rationale"):
                ingest_review_export(e, m, c, Path(tmp) / "ledger.jsonl")

if __name__ == "__main__":
    unittest.main()

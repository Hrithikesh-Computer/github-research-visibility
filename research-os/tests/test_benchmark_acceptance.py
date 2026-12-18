import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from research_os.engine.benchmark_acceptance import (
    BenchmarkAcceptanceError, accept_benchmark_record,
)

SOURCE = "src-0123456789abcdef01234567"
CANDIDATE = "btc-0123456789abcdef01234567"
PDF_SHA = "a" * 64
DECISION_ID = "rd-0123456789abcdef01234567"


def fixtures(tmp):
    review_path = Path(tmp) / "decisions.jsonl"
    accepted_path = Path(tmp) / "accepted.jsonl"
    review = {
        "decision_id": DECISION_ID, "candidate_id": CANDIDATE, "source_id": SOURCE,
        "pdf_sha256": PDF_SHA, "page_number": 4, "status": "approved",
        "reviewer": "reviewer-1", "reviewed_at": "2026-12-18T10:00:00Z",
        "raw_row_sha256": "b" * 64,
    }
    review_path.write_text(json.dumps(review) + "\n", encoding="utf-8")
    record = {
        "source_id": SOURCE, "page_number": 4, "task": "question answering",
        "model": "Model X", "dataset": "PopQA", "dataset_split": "test",
        "metric": "accuracy", "metric_unit": "percent", "metric_value": 81.2,
        "metric_direction": "higher_is_better", "evaluation_protocol": "zero-shot",
        "shot_count": 0, "data_contamination_policy": "not reported",
        "review_status": "reviewed", "reported_by_source": True,
        "independently_reproduced": False, "reviewer": "reviewer-1",
    }
    identity = {key: record.get(key) for key in (
        "source_id", "page_number", "task", "model", "dataset", "dataset_split",
        "metric", "metric_unit", "metric_value", "metric_direction",
        "evaluation_protocol", "shot_count", "data_contamination_policy",
    )}
    record["benchmark_id"] = "bm-" + hashlib.sha256(
        json.dumps(identity, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()[:24]
    record.update({
        "candidate_id": CANDIDATE, "review_decision_id": DECISION_ID,
        "reviewed_by": "reviewer-1", "reviewed_at": "2026-12-18T10:00:00Z",
        "review_notes": "Verified model and metric alignment against the source page.",
    })
    return review_path, accepted_path, record


class BenchmarkAcceptanceTests(unittest.TestCase):
    def test_accepts_complete_record_with_approved_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            reviews, accepted, record = fixtures(tmp)
            result = accept_benchmark_record(record, reviews, accepted)
            self.assertTrue(result["accepted"])
            row = json.loads(accepted.read_text().strip())
            self.assertEqual(row["scientific_validation"], "not_established")

    def test_blocks_rejected_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            reviews, accepted, record = fixtures(tmp)
            row = json.loads(reviews.read_text())
            row["status"] = "rejected"
            reviews.write_text(json.dumps(row) + "\n")
            with self.assertRaisesRegex(BenchmarkAcceptanceError, "Only approved"):
                accept_benchmark_record(record, reviews, accepted)

    def test_blocks_source_or_page_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            reviews, accepted, record = fixtures(tmp)
            record["page_number"] = 5
            with self.assertRaisesRegex(BenchmarkAcceptanceError, "page"):
                accept_benchmark_record(record, reviews, accepted)

    def test_blocks_missing_protocol(self):
        with tempfile.TemporaryDirectory() as tmp:
            reviews, accepted, record = fixtures(tmp)
            record["evaluation_protocol"] = ""
            with self.assertRaisesRegex(BenchmarkAcceptanceError, "metadata invalid"):
                accept_benchmark_record(record, reviews, accepted)

    def test_blocks_reproduction_claim_without_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            reviews, accepted, record = fixtures(tmp)
            record["independently_reproduced"] = True
            with self.assertRaisesRegex(BenchmarkAcceptanceError, "reproduction"):
                accept_benchmark_record(record, reviews, accepted)

    def test_idempotent_acceptance(self):
        with tempfile.TemporaryDirectory() as tmp:
            reviews, accepted, record = fixtures(tmp)
            first = accept_benchmark_record(record, reviews, accepted)
            stored = json.loads(accepted.read_text().strip())
            record = {key: value for key, value in stored.items() if key not in {"acceptance_status", "accepted_at", "scientific_validation"}}
            second = accept_benchmark_record(record, reviews, accepted)
            self.assertTrue(first["accepted"])
            self.assertTrue(second["idempotent"])

if __name__ == "__main__":
    unittest.main()

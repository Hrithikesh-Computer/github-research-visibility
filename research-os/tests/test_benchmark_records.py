import unittest
from research_os.engine.benchmark_records import compare_benchmark_records, validate_benchmark_record

def record(**overrides):
    value = {
        "benchmark_id":"bm-0123456789ab",
        "source_id":"src-0123456789abcdef01234567",
        "page_number":4,
        "task":"open-domain question answering",
        "model":"Model A",
        "dataset":"PopQA",
        "dataset_split":"test",
        "metric":"accuracy",
        "metric_unit":"percent",
        "metric_value":54.9,
        "metric_direction":"higher_is_better",
        "evaluation_protocol":"zero-shot; greedy decoding",
        "shot_count":0,
        "data_contamination_policy":"not reported",
        "review_status":"reviewed",
    }
    value.update(overrides)
    return value

class BenchmarkRecordTests(unittest.TestCase):
    def test_valid_page_cited_record(self):
        self.assertEqual(validate_benchmark_record(record()), [])
    def test_rejects_boolean_as_numeric_metric(self):
        self.assertIn("invalid_metric_value", validate_benchmark_record(record(metric_value=True)))
    def test_rejects_invalid_page(self):
        self.assertIn("invalid_page_number", validate_benchmark_record(record(page_number=0)))
    def test_missing_protocol_blocks_comparison(self):
        result = compare_benchmark_records(record(), record(evaluation_protocol=""))
        self.assertFalse(result["comparable"])
        self.assertEqual(result["status"], "insufficient_metadata")
    def test_different_protocols_are_not_comparable(self):
        result = compare_benchmark_records(record(), record(model="Model B", evaluation_protocol="five-shot"))
        self.assertFalse(result["comparable"])
        self.assertIn("evaluation_protocol", result["mismatches"])
    def test_unreviewed_records_require_review(self):
        result = compare_benchmark_records(record(review_status="candidate"), record(model="Model B"))
        self.assertFalse(result["comparable"])
        self.assertEqual(result["status"], "review_required")
    def test_model_difference_alone_does_not_block_comparison(self):
        result = compare_benchmark_records(record(), record(model="Model B"))
        self.assertTrue(result["comparable"])
        self.assertEqual(result["status"], "comparable")

if __name__ == "__main__":
    unittest.main()

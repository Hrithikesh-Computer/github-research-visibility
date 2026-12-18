import unittest
from research_os.engine.benchmark_table_candidates import extract_benchmark_candidates

SOURCE = "src-0123456789abcdef01234567"

class BenchmarkTableCandidateTests(unittest.TestCase):
    def test_extracts_page_anchored_candidate_without_claiming_verified_metadata(self):
        rows = extract_benchmark_candidates([{
            "page_number": 7,
            "text": "Model\tAccuracy\nLlama-3-8B\tAccuracy 72.4\n"
        }], SOURCE)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["page_number"], 7)
        self.assertEqual(row["metric_candidate"], "accuracy")
        self.assertEqual(row["numeric_values"], ["72.4"])
        self.assertEqual(row["review_status"], "needs_review")
        self.assertIsNone(row["dataset"])
        self.assertIsNone(row["evaluation_protocol"])

    def test_ignores_numbers_without_metric_cue(self):
        rows = extract_benchmark_candidates([{
            "page_number": 2, "text": "We evaluate 12 models across 4 datasets."
        }], SOURCE)
        self.assertEqual(rows, [])

    def test_deterministic_candidate_id(self):
        page = [{"page_number": 3, "text": "Model A F1 0.81"}]
        first = extract_benchmark_candidates(page, SOURCE)
        second = extract_benchmark_candidates(page, SOURCE)
        self.assertEqual(first[0]["candidate_id"], second[0]["candidate_id"])

    def test_rejects_malformed_source_id(self):
        with self.assertRaises(ValueError):
            extract_benchmark_candidates([], "unknown")

if __name__ == "__main__":
    unittest.main()

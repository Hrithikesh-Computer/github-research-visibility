import json
import tempfile
import unittest
from pathlib import Path

from research_os.engine.experiment_engine import (
    ExperimentError, register_experiment_spec, record_experiment_run,
)

BENCH = {
    "benchmark_id": "bm-0123456789abcdef01234567",
    "source_id": "src-0123456789abcdef01234567", "page_number": 3,
    "task": "retrieval", "model": "Model A", "dataset": "Dataset A",
    "dataset_split": "test", "metric": "recall", "metric_unit": "percent",
    "metric_value": 90.0, "metric_direction": "higher_is_better",
    "evaluation_protocol": "fixed top-k", "review_status": "reviewed",
    "shot_count": 0, "data_contamination_policy": "not reported",
}
SPEC = {
    "benchmark_id": BENCH["benchmark_id"], "hypothesis": "Changing chunk size improves recall.",
    "model_name": "Model A", "model_version": "v1", "dataset_name": "Dataset A",
    "dataset_version": "1.0", "dataset_split": "test", "task": "retrieval",
    "metric": "recall", "metric_unit": "percent", "metric_direction": "higher_is_better",
    "evaluation_protocol": "fixed top-k", "code_revision": "abc123",
    "configuration": {"chunk_size": 512, "top_k": 5}, "seed": 42,
    "environment": {"python": "3.12", "framework": "test"},
}


class ExperimentEngineTests(unittest.TestCase):
    def test_registers_approved_spec_and_records_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            specs, runs = Path(tmp)/"specs.jsonl", Path(tmp)/"runs.jsonl"
            registered = register_experiment_spec(SPEC, BENCH, "reviewer", "Approved bounded experiment.", specs)
            row = json.loads(specs.read_text())
            receipt = {
                "experiment_id": registered["experiment_id"], "spec_sha256": row["spec_sha256"],
                "code_revision": "abc123", "status": "completed", "metrics": {"recall": 91.2},
                "environment": {"python": "3.12", "framework": "test"},
                "artifacts": [{"name": "metrics.json", "sha256": "a"*64}],
                "seed": 42, "started_at": "2026-12-18T10:00:00Z", "completed_at": "2026-12-18T10:02:00Z",
            }
            result = record_experiment_run(receipt, specs, runs)
            self.assertTrue(result["recorded"])
            self.assertEqual(json.loads(runs.read_text())["scientific_validation"], "not_established")

    def test_rejects_unreviewed_benchmark(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = dict(BENCH, review_status="candidate")
            with self.assertRaisesRegex(ExperimentError, "human-reviewed"):
                register_experiment_spec(SPEC, bad, "reviewer", "Approval", Path(tmp)/"specs.jsonl")

    def test_rejects_missing_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = dict(SPEC)
            bad.pop("configuration")
            with self.assertRaisesRegex(ExperimentError, "missing_configuration"):
                register_experiment_spec(bad, BENCH, "reviewer", "Approval", Path(tmp)/"specs.jsonl")

    def test_rejects_modified_spec_checksum(self):
        with tempfile.TemporaryDirectory() as tmp:
            specs, runs = Path(tmp)/"specs.jsonl", Path(tmp)/"runs.jsonl"
            registered = register_experiment_spec(SPEC, BENCH, "reviewer", "Approval", specs)
            row = json.loads(specs.read_text())
            receipt = {"experiment_id": registered["experiment_id"], "spec_sha256": "f"*64,
                "code_revision": "abc123", "status": "completed", "metrics": {"recall": 90},
                "environment": {"python": "3.12"}}
            with self.assertRaisesRegex(ExperimentError, "checksum"):
                record_experiment_run(receipt, specs, runs)

    def test_rejects_nonfinite_metric(self):
        with tempfile.TemporaryDirectory() as tmp:
            specs = Path(tmp)/"specs.jsonl"
            registered = register_experiment_spec(SPEC, BENCH, "reviewer", "Approval", specs)
            row = json.loads(specs.read_text())
            receipt = {"experiment_id": registered["experiment_id"], "spec_sha256": row["spec_sha256"],
                "code_revision": "abc123", "status": "completed", "metrics": {"recall": float("nan")},
                "environment": {"python": "3.12"}}
            with self.assertRaises(ExperimentError):
                record_experiment_run(receipt, specs, Path(tmp)/"runs.jsonl")

    def test_idempotent_spec_registration(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"specs.jsonl"
            first = register_experiment_spec(SPEC, BENCH, "reviewer", "Approval", path)
            second = register_experiment_spec(SPEC, BENCH, "reviewer", "Approval", path)
            self.assertTrue(first["registered"])
            self.assertTrue(second["idempotent"])

if __name__ == "__main__":
    unittest.main()

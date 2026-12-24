import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = (
    ".github/workflows/engineering-analysis.yml",
    ".github/workflows/engineering-knowledge.yml",
)


class EngineeringWorkflowAgeRuntimeTests(unittest.TestCase):
    def test_both_workflows_pin_age_v140_for_generation_and_persistence(self):
        for relative_path in WORKFLOWS:
            with self.subTest(workflow=relative_path):
                workflow = (ROOT / relative_path).read_text(encoding="utf-8")
                self.assertEqual(workflow.count("go install filippo.io/age/cmd/...@v1.4.0"), 2)
                self.assertEqual(workflow.count('grep -F "1.4.0"'), 2)
                self.assertIn('go-version: "1.27.0"', workflow)
                self.assertNotIn("apt-get install", workflow)

    def test_operational_health_uses_native_age_without_external_plugin(self):
        workflow = (
            ROOT / ".github/workflows/operational-health.yml"
        ).read_text(encoding="utf-8")
        self.assertIn("go-version: \"1.27.0\"", workflow)
        self.assertIn("go install filippo.io/age/cmd/...@v1.4.0", workflow)
        self.assertIn('age --decrypt --identity "$identity"', workflow)
        self.assertNotIn("age-plugin-pq", workflow)

    def test_generation_checks_post_quantum_round_trip_before_work(self):
        for relative_path in WORKFLOWS:
            with self.subTest(workflow=relative_path):
                workflow = (ROOT / relative_path).read_text(encoding="utf-8")
                self.assertIn("Verify post-quantum encryption and decryption", workflow)
                self.assertIn('age --encrypt --recipient "$AGE_RECIPIENT"', workflow)
                self.assertIn('age --decrypt --identity "$identity"', workflow)
                self.assertIn('cmp "$temp_dir/plain.txt" "$temp_dir/decrypted.txt"', workflow)

    def test_persistence_installs_age_only_when_artifact_needs_decryption(self):
        for relative_path in WORKFLOWS:
            with self.subTest(workflow=relative_path):
                workflow = (ROOT / relative_path).read_text(encoding="utf-8")
                persistence = workflow.split("  persist-", 1)[1]
                self.assertIn("Install pinned age v1.4.0", persistence)
                self.assertIn("Decrypt", persistence)
                self.assertIn("age --decrypt", persistence)
                self.assertIn("steps.receipt.outputs.skip != 'true'", persistence)


if __name__ == "__main__":
    unittest.main()

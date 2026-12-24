from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = {
    "engineering-analysis": ROOT / ".github/workflows/engineering-analysis.yml",
    "engineering-knowledge": ROOT / ".github/workflows/engineering-knowledge.yml",
}


class MultiWorkflowPersistenceIdempotencyTests(unittest.TestCase):
    def test_each_writer_checks_receipt_before_artifact_download(self):
        for name, path in WORKFLOWS.items():
            with self.subTest(workflow=name):
                workflow = path.read_text(encoding="utf-8")
                persistence = workflow.split("  persist-", 1)[1]
                self.assertLess(
                    persistence.index("Check durable receipt for this workflow run"),
                    persistence.index("Download encrypted"),
                )
                self.assertIn("WORKFLOW_RUN_ID: ${{ github.run_id }}", persistence)
                self.assertIn("persistence_receipts/$WORKFLOW_RUN_ID.json", persistence)

    def test_each_writer_skips_duplicate_run_and_commits_receipt_with_state(self):
        for name, path in WORKFLOWS.items():
            with self.subTest(workflow=name):
                workflow = path.read_text(encoding="utf-8")
                persistence = workflow.split("  persist-", 1)[1]
                self.assertIn("if: steps.receipt.outputs.skip != 'true'", persistence)
                self.assertIn("source_state_revision", persistence)
                staging_commands = [line.strip() for line in persistence.splitlines() if line.strip().startswith("git add ")]
                self.assertTrue(
                    any("data/ingestion/" in line and ("-A" in line or '"$receipt"' in line) for line in staging_commands),
                    f"{name} must stage the receipt together with ingestion state",
                )
                self.assertIn("git push origin HEAD:main", persistence)
                self.assertNotIn("push --force", persistence)


if __name__ == "__main__":
    unittest.main()

"""Ensure private age identities are isolated to persistence jobs."""

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class WorkflowSecretBoundaryTests(unittest.TestCase):
    def test_private_age_identity_is_only_in_persistence_jobs(self):
        cases = (
            (
                ".github/workflows/human-approval.yml",
                "  prepare-human-decision:\n",
                "\n  persist-human-decision:\n",
            ),
            (
                ".github/workflows/weekly-content-production.yml",
                "  generate-drafts:\n",
                "\n  persist-drafts:\n",
            ),
            (
                ".github/workflows/media-production.yml",
                "  generate-media:\n",
                "\n  persist-media:\n",
            ),
        )

        for relative_path, producer_start, persistence_start in cases:
            with self.subTest(workflow=relative_path):
                workflow = (ROOT / relative_path).read_text(encoding="utf-8")
                producer_begin = workflow.index(producer_start)
                persistence_begin = workflow.index(persistence_start, producer_begin)
                producer_job = workflow[producer_begin:persistence_begin]
                persistence_job = workflow[persistence_begin:]

                self.assertNotIn("AGE_IDENTITY", producer_job)
                self.assertNotIn("STATE_ARTIFACT_AGE_IDENTITY", producer_job)
                self.assertIn(
                    "AGE_RECIPIENT: ${{ vars.STATE_ARTIFACT_AGE_RECIPIENT }}",
                    producer_job,
                )
                self.assertIn(
                    "AGE_IDENTITY: ${{ secrets.STATE_ARTIFACT_AGE_IDENTITY }}",
                    persistence_job,
                )


if __name__ == "__main__":
    unittest.main()

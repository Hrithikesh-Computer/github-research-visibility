import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STATE_WORKFLOWS = (
    ".github/workflows/persistent-ingestion.yml",
    ".github/workflows/engineering-analysis.yml",
    ".github/workflows/engineering-knowledge.yml",
    ".github/workflows/living-portfolio.yml",
    ".github/workflows/end-to-end-pipeline.yml",
    ".github/workflows/human-approval.yml",
    ".github/workflows/media-production.yml",
    ".github/workflows/weekly-content-production.yml",
)


class StateEncryptionPreflightTests(unittest.TestCase):
    def test_every_private_state_transfer_workflow_checks_both_key_halves(self):
        for relative_path in STATE_WORKFLOWS:
            with self.subTest(workflow=relative_path):
                content = (ROOT / relative_path).read_text(encoding="utf-8")
                start = content.find("- name: Validate")
                self.assertGreaterEqual(start, 0, "missing preflight step")
                end = content.find("\n      - name:", start + 10)
                block = content[start:end if end >= 0 else None]
                self.assertIn(
                    "AGE_RECIPIENT: ${{ vars.STATE_ARTIFACT_AGE_RECIPIENT }}",
                    block,
                )
                self.assertIn(
                    "AGE_IDENTITY: ${{ secrets.STATE_ARTIFACT_AGE_IDENTITY }}",
                    block,
                )
                self.assertIn('test -n "$AGE_RECIPIENT"', block)
                self.assertIn('test -n "$AGE_IDENTITY"', block)


if __name__ == "__main__":
    unittest.main()

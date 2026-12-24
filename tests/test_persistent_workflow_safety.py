import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "persistent-ingestion.yml"


class PersistentWorkflowSafetyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = WORKFLOW.read_text(encoding="utf-8")
        cls.generation, cls.persistence = cls.workflow.split("  persist-ingestion:", 1)

    def test_serializes_ingestion_runs(self):
        self.assertIn("group: private-state-writes", self.workflow)
        self.assertIn("cancel-in-progress: false", self.workflow)

    def test_generation_has_no_private_state_write_credential(self):
        self.assertIn("STATE_REPOSITORY_READ_TOKEN", self.generation)
        self.assertNotIn("STATE_REPOSITORY_WRITE_TOKEN", self.generation)
        self.assertIn("persist-credentials: false", self.generation)

    def test_persistence_job_owns_the_write_credential(self):
        self.assertIn("STATE_REPOSITORY_WRITE_TOKEN", self.persistence)
        self.assertIn("persist-credentials: true", self.persistence)
        self.assertIn("git push origin HEAD:main", self.persistence)

    def test_generation_artifact_is_encrypted_and_short_lived(self):
        self.assertIn("age --encrypt", self.generation)
        self.assertIn("age --decrypt", self.persistence)
        self.assertIn("retention-days: 1", self.workflow)

    def test_stale_state_is_rejected_and_never_force_pushed(self):
        self.assertIn("state-base-revision.txt", self.workflow)
        self.assertIn('test "$expected" = "$actual"', self.persistence)
        self.assertIn("Refusing stale write", self.persistence)
        self.assertNotIn("push --force", self.workflow)
        self.assertNotIn("push -f ", self.workflow)

    def test_backup_and_recovery_gate_persistence(self):
        self.assertIn("backup_ingestion_state.py verify", self.generation)
        self.assertIn("audit_ingestion_integrity.py", self.generation)
        self.assertIn("verify_ingestion_recovery.py", self.generation)

    def test_private_state_branch_is_separate_from_application_checkout(self):
        self.assertIn("repository: ${{ vars.STATE_REPOSITORY }}", self.workflow)
        self.assertIn("ref: main", self.workflow)
        self.assertIn("path: state-checkout", self.workflow)

    def test_persistence_is_idempotent_for_a_retried_workflow_run(self):
        receipt_check = self.persistence.index("Check durable receipt for this workflow run")
        artifact_download = self.persistence.index("Download encrypted ingestion state")
        self.assertLess(receipt_check, artifact_download)
        self.assertIn("WORKFLOW_RUN_ID: ${{ github.run_id }}", self.persistence)
        self.assertIn('[[ "$WORKFLOW_RUN_ID" =~ ^[0-9]+$ ]]', self.persistence)
        self.assertIn('persistence_receipts/$WORKFLOW_RUN_ID.json', self.persistence)
        self.assertIn("if: steps.receipt.outputs.skip != 'true'", self.persistence)

    def test_receipt_and_state_are_committed_together(self):
        self.assertIn("source_state_revision", self.persistence)
        self.assertIn('git add "$receipt"', self.persistence)
        self.assertIn("persist state and workflow receipt", self.persistence)
        self.assertIn("git push origin HEAD:main", self.persistence)


if __name__ == "__main__":
    unittest.main()

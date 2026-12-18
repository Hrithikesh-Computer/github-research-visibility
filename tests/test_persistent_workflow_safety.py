import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "persistent-ingestion.yml"


class PersistentWorkflowSafetyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = WORKFLOW.read_text(encoding="utf-8")

    def test_serializes_ingestion_runs(self):
        self.assertIn("group: persistent-repository-ingestion", self.workflow)
        self.assertIn("cancel-in-progress: false", self.workflow)

    def test_refreshes_remote_state_before_every_retry(self):
        self.assertIn("git -C state-checkout fetch origin main", self.workflow)
        self.assertIn("git -C state-checkout reset --hard origin/main", self.workflow)
        self.assertIn("for attempt in 1 2 3", self.workflow)
        self.assertIn("Re-run reconciliation against the refreshed checkpoint", self.workflow)

    def test_never_force_pushes_durable_state(self):
        self.assertNotIn("push --force", self.workflow)
        self.assertNotIn("push -f ", self.workflow)
        self.assertIn("push origin HEAD:main", self.workflow)
        self.assertNotIn("push origin HEAD:ingestion-state", self.workflow)

    def test_state_branch_is_separate_from_application_checkout(self):
        self.assertIn("repository: ${{ vars.STATE_REPOSITORY }}", self.workflow)
        self.assertIn("ref: main", self.workflow)
        self.assertIn("path: state-checkout", self.workflow)
        self.assertIn("state-checkout/data/ingestion", self.workflow)

    def test_backup_and_recovery_gate_persistence(self):
        self.assertIn("backup_ingestion_state.py verify", self.workflow)
        self.assertIn("audit_ingestion_integrity.py", self.workflow)
        self.assertIn("verify_ingestion_recovery.py", self.workflow)


if __name__ == "__main__":
    unittest.main()

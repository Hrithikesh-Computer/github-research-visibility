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

    def test_checks_remote_state_before_push(self):
        self.assertIn("git fetch origin ingestion-state", self.workflow)
        self.assertIn('RESTORED_HEAD="$(git rev-parse HEAD)"', self.workflow)
        self.assertIn('REMOTE_HEAD="$(git rev-parse origin/ingestion-state)"', self.workflow)
        self.assertIn('if [ "$RESTORED_HEAD" != "$REMOTE_HEAD" ]', self.workflow)

    def test_never_force_pushes_durable_state(self):
        self.assertNotIn("push --force", self.workflow)
        self.assertNotIn("push -f ", self.workflow)
        self.assertIn("push origin HEAD:ingestion-state", self.workflow)

    def test_state_branch_is_separate_from_application_checkout(self):
        self.assertIn("path: state-checkout", self.workflow)
        self.assertIn("state-checkout/data/ingestion", self.workflow)


if __name__ == "__main__":
    unittest.main()

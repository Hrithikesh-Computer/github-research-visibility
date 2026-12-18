import unittest
from pathlib import Path


WORKFLOW = (
    Path(__file__).resolve().parents[1]
    / ".github"
    / "workflows"
    / "persistent-ingestion.yml"
)


class PersistentIngestionWorkflowSafetyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = WORKFLOW.read_text(encoding="utf-8")

    def test_serializes_runs_without_cancelling_active_ingestion(self):
        self.assertIn("group: persistent-repository-ingestion", self.workflow)
        self.assertIn("cancel-in-progress: false", self.workflow)

    def test_uses_dedicated_state_branch(self):
        self.assertIn("ref: ingestion-state", self.workflow)
        self.assertIn("HEAD:ingestion-state", self.workflow)

    def test_refuses_to_overwrite_a_newer_remote_state(self):
        self.assertIn('git fetch origin ingestion-state', self.workflow)
        self.assertIn('git rev-parse origin/ingestion-state', self.workflow)
        self.assertIn('RESTORED_HEAD', self.workflow)
        self.assertIn('REMOTE_HEAD', self.workflow)
        self.assertIn('refusing to overwrite it', self.workflow)

    def test_never_force_pushes_state(self):
        self.assertNotRegex(self.workflow, r'git\\s+push[^\\n]*--force')
        self.assertNotRegex(self.workflow, r'git\\s+push[^\\n]*-f(?:\\s|$)')

    def test_write_permission_is_scoped_to_contents(self):
        self.assertIn("permissions:\\n  contents: write", self.workflow)


if __name__ == "__main__":
    unittest.main()

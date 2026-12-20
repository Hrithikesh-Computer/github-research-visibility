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
        self.assertIn("group: private-state-writes", self.workflow)
        self.assertIn("cancel-in-progress: false", self.workflow)

    def test_uses_configured_private_state_repository_main_branch(self):
        self.assertIn("repository: ${{ vars.STATE_REPOSITORY }}", self.workflow)
        self.assertIn("ref: main", self.workflow)
        self.assertIn("HEAD:main", self.workflow)
        self.assertNotRegex(self.workflow, r"(?m)^\s*ref:\s*ingestion-state\s*$")
        self.assertNotRegex(self.workflow, r"(?m)\bHEAD:ingestion-state\b")
        self.assertIn("group: private-state-writes", self.workflow)

    def test_retries_refresh_durable_state_before_replay(self):
        self.assertIn("for attempt in 1 2 3", self.workflow)
        self.assertIn("git -C state-checkout fetch origin main", self.workflow)
        self.assertIn("git -C state-checkout reset --hard origin/main", self.workflow)
        self.assertIn("python scripts/ingest_github_events.py --config config/repositories.json", self.workflow)
        self.assertIn("Unable to persist ingestion state after three attempts", self.workflow)

    def test_never_force_pushes_state(self):
        self.assertNotIn("--force", self.workflow)
        self.assertNotIn("push -f ", self.workflow)
        self.assertNotIn("push --force", self.workflow)

    def test_github_token_is_read_only_and_state_writes_use_dedicated_token(self):
        self.assertIn("permissions:" + chr(10) + "  contents: read", self.workflow)
        self.assertNotIn("permissions:" + chr(10) + "  contents: write", self.workflow)
        self.assertIn("GH_TOKEN: ${{ secrets.STATE_REPOSITORY_WRITE_TOKEN }}", self.workflow)


if __name__ == "__main__":
    unittest.main()

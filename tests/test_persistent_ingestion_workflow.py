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
        cls.generation, cls.persistence = cls.workflow.split("  persist-ingestion:", 1)

    def test_serializes_runs_without_cancelling_active_ingestion(self):
        self.assertIn("group: private-state-writes", self.workflow)
        self.assertIn("cancel-in-progress: false", self.workflow)

    def test_generation_uses_only_read_only_state_credentials(self):
        self.assertIn("STATE_REPOSITORY_READ_TOKEN", self.generation)
        self.assertIn("persist-credentials: false", self.generation)
        self.assertNotIn("STATE_REPOSITORY_WRITE_TOKEN", self.generation)
        self.assertNotIn("git push", self.generation)

    def test_persistence_is_the_only_state_writer(self):
        self.assertIn("STATE_REPOSITORY_WRITE_TOKEN", self.persistence)
        self.assertIn("persist-credentials: true", self.persistence)
        self.assertIn("git push origin HEAD:main", self.persistence)
        self.assertNotIn("STATE_REPOSITORY_WRITE_TOKEN", self.generation)

    def test_private_state_artifact_is_encrypted(self):
        self.assertIn("age --encrypt", self.generation)
        self.assertIn("age --decrypt", self.persistence)
        self.assertIn("encrypted-ingestion-state", self.workflow)
        self.assertIn("retention-days: 1", self.workflow)

    def test_stale_snapshot_is_rejected_before_persistence(self):
        self.assertIn("state-base-revision.txt", self.workflow)
        self.assertIn('expected="$(cat ../ingestion-transfer/state-base-revision.txt)"', self.persistence)
        self.assertIn('actual="$(git rev-parse HEAD)"', self.persistence)
        self.assertIn('test "$expected" = "$actual"', self.persistence)
        self.assertIn("Refusing stale write", self.persistence)

    def test_integrity_and_recovery_checks_precede_artifact_creation(self):
        self.assertIn("backup_ingestion_state.py verify", self.generation)
        self.assertIn("audit_ingestion_integrity.py", self.generation)
        self.assertIn("verify_ingestion_recovery.py", self.generation)
        self.assertLess(
            self.generation.index("verify_ingestion_recovery.py"),
            self.generation.index('age --encrypt --recipient "$AGE_RECIPIENT" --output ingestion-transfer.tar.gz.age'),
        )

    def test_never_force_pushes_state(self):
        self.assertNotIn("--force", self.workflow)
        self.assertNotIn("push -f ", self.workflow)
        self.assertNotIn("push --force", self.workflow)

    def test_only_private_state_main_branch_is_persisted(self):
        self.assertIn("repository: ${{ vars.STATE_REPOSITORY }}", self.workflow)
        self.assertIn("ref: main", self.workflow)
        self.assertIn("HEAD:main", self.persistence)


if __name__ == "__main__":
    unittest.main()

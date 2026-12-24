from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class DurableQueueWorkflowIntegrationTests(unittest.TestCase):
    def test_analysis_consumes_fifo_and_completes_evidence_record(self):
        workflow = (ROOT / ".github/workflows/engineering-analysis.yml").read_text(encoding="utf-8")
        self.assertIn('cron: "43 */6 * * *"', workflow)
        self.assertIn("claim-next", workflow)
        self.assertIn("--lease-owner", workflow)
        self.assertIn("--lease-generation", workflow)
        self.assertIn("steps.handoff.outputs.has_work == 'true'", workflow)
        self.assertIn("--expected-status accepted", workflow)
        self.assertIn("--to-status completed", workflow)
        self.assertIn("needs.generate-analysis.outputs.has_work == 'true'", workflow)

    def test_analysis_persists_partial_batches_before_completing_source(self):
        workflow = (ROOT / ".github/workflows/engineering-analysis.yml").read_text(encoding="utf-8")
        self.assertIn("events_pending", workflow)
        self.assertIn("persist partial analysis", workflow)
        self.assertLess(workflow.index("events_pending"), workflow.index("--to-status completed"))

    def test_knowledge_consumes_fifo_and_persists_completed_record(self):
        workflow = (ROOT / ".github/workflows/engineering-knowledge.yml").read_text(encoding="utf-8")
        self.assertIn('cron: "13 1-23/6 * * *"', workflow)
        self.assertIn("claim-next", workflow)
        self.assertIn("--lease-owner", workflow)
        self.assertIn("--lease-generation", workflow)
        self.assertIn("steps.handoff.outputs.has_work == 'true'", workflow)
        self.assertIn("consumed-handoff.json", workflow)
        self.assertIn("operations/handoffs/$handoff_id.json", workflow)
        self.assertIn("needs.build-knowledge.outputs.has_work == 'true'", workflow)

    def test_consumer_schedules_are_staggered_after_ingestion(self):
        ingestion = (ROOT / ".github/workflows/persistent-ingestion.yml").read_text(encoding="utf-8")
        analysis = (ROOT / ".github/workflows/engineering-analysis.yml").read_text(encoding="utf-8")
        knowledge = (ROOT / ".github/workflows/engineering-knowledge.yml").read_text(encoding="utf-8")
        self.assertIn('cron: "13 */6 * * *"', ingestion)
        self.assertIn('cron: "43 */6 * * *"', analysis)
        self.assertIn('cron: "13 1-23/6 * * *"', knowledge)


if __name__ == "__main__":
    unittest.main()

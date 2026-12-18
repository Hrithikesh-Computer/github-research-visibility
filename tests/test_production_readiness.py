import json
import tempfile
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from production_readiness import build_report

class ProductionReadinessTests(unittest.TestCase):
    def fixture(self, root):
        for rel in [
            "scripts/run_pipeline.py", "scripts/ingest_github_events.py", "scripts/audit_media_review.py",
            "scripts/persist_media_files.py", "scripts/backup_ingestion_state.py",
            "scripts/collect_operational_metrics.py", "dashboard/build_dashboard.py",
            "dashboard/app.js", "dashboard/index.html",
            ".github/workflows/persistent-ingestion.yml",
            ".github/workflows/end-to-end-pipeline.yml",
            ".github/workflows/media-production.yml",
            ".github/workflows/production-readiness.yml",
            "tests/test_persistent_ingestion_contract.py",
            "tests/test_pipeline_contracts.py",
            "tests/test_media_review_integration.py",
        ]:
            path=root/rel; path.parent.mkdir(parents=True,exist_ok=True); path.write_text("# fixture\n")
        configs={
            "repositories.json":{"repositories":[{"full_name":"org/public","visibility":"public","enabled":True},{"full_name":"org/private","visibility":"private","enabled":False}],"private_repository_ingestion":{"enabled":False}},
            "knowledge_map.json":{},
            "portfolio.json":{"visibility":{"allow_private_sources":False,"publish_directly":False}},
            "content.json":{"editorial_policy":{"private_sources_allowed":False,"direct_publish":False}},
            "media.json":{"provider":"tts_ai","publishing":{"direct_publish":False,"social_scheduling":False,"media_review_required":True}},
        }
        for name,data in configs.items():
            path=root/"config"/name; path.parent.mkdir(parents=True,exist_ok=True); path.write_text(json.dumps(data))

    def test_safe_configuration_is_ready_with_warnings_without_credentials(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.fixture(root)
            report=build_report(root,environ={})
            self.assertEqual(report["overall"],"ready_with_warnings")
            self.assertFalse(report["external_publishing"])
            self.assertFalse(report["private_repository_ingestion"])

    def test_private_ingestion_or_direct_publish_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.fixture(root)
            path=root/"config/repositories.json"; data=json.loads(path.read_text())
            data["private_repository_ingestion"]["enabled"]=True
            path.write_text(json.dumps(data))
            report=build_report(root,environ={"GITHUB_TOKEN":"present"})
            self.assertEqual(report["overall"],"blocked")
            guard=next(x for x in report["checks"] if x["name"]=="privacy_and_publish_guards")
            self.assertEqual(guard["status"],"fail")

    def test_missing_required_file_blocks_readiness(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.fixture(root)
            (root/"scripts/run_pipeline.py").unlink()
            report=build_report(root,environ={})
            self.assertEqual(report["overall"],"blocked")
            self.assertTrue(any(x["name"]=="required_files" and x["status"]=="fail" for x in report["checks"]))

    def test_malformed_persisted_checkpoint_blocks_readiness(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.fixture(root)
            state=root/"state"; state.mkdir()
            (state/"state.json").write_text('{"schema_version": 2, "repositories": {}}')
            report=build_report(root,state_dir=state,environ={})
            self.assertEqual(report["overall"],"blocked")
            check=next(x for x in report["checks"] if x["name"]=="persistent_state")
            self.assertEqual(check["status"],"fail")

    def test_valid_persisted_checkpoint_is_recognized(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.fixture(root)
            state=root/"state"; state.mkdir()
            (state/"state.json").write_text(json.dumps({"schema_version":1,"repositories":{}}))
            (state/"events.jsonl").write_text('{"event_id":"e1"}\n')
            report=build_report(root,state_dir=state,environ={})
            check=next(x for x in report["checks"] if x["name"]=="persistent_state")
            self.assertEqual(check["status"],"pass")

    def test_invalid_json_blocks_readiness(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.fixture(root)
            (root/"config/content.json").write_text("{invalid")
            report=build_report(root,environ={})
            self.assertEqual(report["overall"],"blocked")

if __name__ == "__main__":
    unittest.main()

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
            "scripts/run_pipeline.py", "scripts/audit_media_review.py",
            "scripts/persist_media_files.py", "scripts/backup_ingestion_state.py",
            "scripts/collect_operational_metrics.py", "dashboard/build_dashboard.py",
            "dashboard/app.js", "dashboard/index.html",
            ".github/workflows/end-to-end-pipeline.yml",
            ".github/workflows/media-production.yml",
        ]:
            path=root/rel; path.parent.mkdir(parents=True,exist_ok=True); path.write_text("# fixture\n")
        configs={
            "repositories.json":{"repositories":[{"full_name":"org/public","visibility":"public","enabled":True},{"full_name":"org/private","visibility":"private","enabled":False}],"private_repository_ingestion":{"enabled":False}},
            "knowledge_map.json":{},
            "portfolio.json":{"visibility":{"allow_private_sources":False,"publish_directly":False}},
            "content.json":{"editorial_policy":{"private_sources_allowed":False,"direct_publish":False}},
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

    def test_invalid_json_blocks_readiness(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.fixture(root)
            (root/"config/content.json").write_text("{invalid")
            report=build_report(root,environ={})
            self.assertEqual(report["overall"],"blocked")

if __name__ == "__main__":
    unittest.main()

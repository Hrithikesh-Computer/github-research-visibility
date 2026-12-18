import json
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from run_pipeline import validate_pipeline_contract


class PipelineContractTests(unittest.TestCase):
    def write_jsonl(self, path, rows):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    def test_valid_evidence_to_content_lineage_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            evidence_id = "evidence-1"
            change_id = "change-1"
            asset_id = "asset-1"
            self.write_jsonl(root / "evidence.jsonl", [{"id": evidence_id}])
            self.write_jsonl(root / "engineering_changes.jsonl", [
                {"id": change_id, "evidence_ids": [evidence_id]}
            ])
            self.write_jsonl(root / "knowledge_links.jsonl", [
                {"link_id": "link-1", "evidence_ids": [evidence_id]}
            ])
            content = root / "content"
            self.write_jsonl(content / "content_assets.jsonl", [{
                "asset_id": asset_id, "asset_revision": "rev-current",
                "evidence_ids": [evidence_id], "source_change_ids": [change_id]
            }])
            self.write_jsonl(content / "content_claims.jsonl", [{
                "claim_id": "claim-1", "asset_id": asset_id, "evidence_ids": [evidence_id]
            }])
            self.write_jsonl(content / "content_approvals.jsonl", [{
                "asset_id": asset_id, "asset_revision": "rev-current", "state": "approved"
            }])
            result = validate_pipeline_contract(root)
            self.assertEqual(result["evidence_records"], 1)
            self.assertFalse(result["external_publishing"])

    def test_orphan_claim_evidence_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_jsonl(root / "evidence.jsonl", [])
            self.write_jsonl(root / "engineering_changes.jsonl", [])
            self.write_jsonl(root / "knowledge_links.jsonl", [])
            content = root / "content"
            self.write_jsonl(content / "content_assets.jsonl", [{
                "asset_id": "asset-1", "asset_revision": "rev-1",
                "evidence_ids": [], "source_change_ids": []
            }])
            self.write_jsonl(content / "content_claims.jsonl", [{
                "claim_id": "claim-1", "asset_id": "asset-1", "evidence_ids": ["missing"]
            }])
            with self.assertRaisesRegex(RuntimeError, "orphan evidence"):
                validate_pipeline_contract(root)

    def test_approved_obsolete_revision_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.write_jsonl(root / "evidence.jsonl", [])
            self.write_jsonl(root / "engineering_changes.jsonl", [])
            self.write_jsonl(root / "knowledge_links.jsonl", [])
            content = root / "content"
            self.write_jsonl(content / "content_assets.jsonl", [{
                "asset_id": "asset-1", "asset_revision": "rev-new",
                "evidence_ids": [], "source_change_ids": []
            }])
            self.write_jsonl(content / "content_claims.jsonl", [])
            self.write_jsonl(content / "content_approvals.jsonl", [{
                "asset_id": "asset-1", "asset_revision": "rev-old", "state": "approved"
            }])
            with self.assertRaisesRegex(RuntimeError, "does not match its current revision"):
                validate_pipeline_contract(root)


if __name__ == "__main__":
    unittest.main()

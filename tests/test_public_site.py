import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts.build_public_site import build, approved_assets

class PublicSiteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.state = self.root / "state"
        self.content = self.state / "content"
        (self.content / "assets").mkdir(parents=True)
        self.state.mkdir(exist_ok=True)
        self.body = "# A verified engineering note\n\nA source-backed observation."
        (self.content / "assets" / "note.md").write_text(self.body, encoding="utf-8")
        self.asset = {
            "asset_id": "asset-1",
            "asset_revision": "revision-1",
            "content_type": "dev_article",
            "title": "A verified engineering note",
            "body_file": "assets/note.md",
            "body_sha256": hashlib.sha256(self.body.encode()).hexdigest(),
            "claim_ids": ["claim-1"],
            "evidence_ids": ["evidence-1"],
        }
        self.approval = {
            "asset_id": "asset-1",
            "asset_revision": "revision-1",
            "evidence_ids": ["evidence-1"],
            "state": "approved",
            "reviewer": "reviewer",
            "updated_at": "2026-12-18T10:00:00Z",
        }
        self.claim = {
            "asset_id": "asset-1",
            "claim_id": "claim-1",
            "statement": "A source-backed observation.",
            "evidence_ids": ["evidence-1"],
        }
        self.evidence = {
            "id": "evidence-1",
            "source_url": "https://github.com/example/project/commit/abc",
        }
        self.write_jsonl(self.content / "content_assets.jsonl", [self.asset])
        self.write_jsonl(self.content / "content_approvals.jsonl", [self.approval])
        self.write_jsonl(self.content / "content_claims.jsonl", [self.claim])
        self.write_jsonl(self.state / "evidence.jsonl", [self.evidence])

    def tearDown(self):
        self.tmp.cleanup()

    @staticmethod
    def write_jsonl(path, rows):
        path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")

    def test_only_exact_approved_revision_is_published(self):
        output = self.root / "site"
        result = build(self.state, output)
        self.assertEqual(result["published_asset_count"], 1)
        article = output / "articles" / "asset-1.html"
        self.assertTrue(article.is_file())
        self.assertIn("A verified engineering note", article.read_text(encoding="utf-8"))

    def test_require_content_rejects_empty_publication(self):
        self.approval["state"] = "in_review"
        self.write_jsonl(self.content / "content_approvals.jsonl", [self.approval])
        with self.assertRaisesRegex(ValueError, "No eligible approved assets"):
            build(self.state, self.root / "empty-site", require_content=True)

    def test_require_content_allows_approved_assets(self):
        result = build(self.state, self.root / "approved-site", require_content=True)
        self.assertEqual(result["published_asset_count"], 1)

    def test_pending_or_rejected_content_is_excluded(self):
        self.approval["state"] = "in_review"
        self.write_jsonl(self.content / "content_approvals.jsonl", [self.approval])
        self.assertEqual(approved_assets(self.state), [])

    def test_stale_revision_is_excluded(self):
        self.approval["asset_revision"] = "old-revision"
        self.write_jsonl(self.content / "content_approvals.jsonl", [self.approval])
        self.assertEqual(approved_assets(self.state), [])

    def test_evidence_mismatch_is_excluded(self):
        self.approval["evidence_ids"] = ["different-evidence"]
        self.write_jsonl(self.content / "content_approvals.jsonl", [self.approval])
        self.assertEqual(approved_assets(self.state), [])

    def test_missing_or_unlinked_evidence_is_excluded(self):
        self.claim["evidence_ids"] = ["missing-evidence"]
        self.write_jsonl(self.content / "content_claims.jsonl", [self.claim])
        self.assertEqual(approved_assets(self.state), [])

    def test_modified_body_is_excluded(self):
        (self.content / "assets" / "note.md").write_text("tampered", encoding="utf-8")
        self.assertEqual(approved_assets(self.state), [])

    def test_html_is_escaped(self):
        self.body = "<script>alert(1)</script>"
        (self.content / "assets" / "note.md").write_text(self.body, encoding="utf-8")
        self.asset["body_sha256"] = hashlib.sha256(self.body.encode()).hexdigest()
        self.write_jsonl(self.content / "content_assets.jsonl", [self.asset])
        output = self.root / "site"
        build(self.state, output)
        article = (output / "articles" / "asset-1.html").read_text(encoding="utf-8")
        self.assertNotIn("<script>", article)
        self.assertIn("&lt;script&gt;", article)

    def test_duplicate_approval_projection_fails_closed(self):
        self.write_jsonl(self.content / "content_approvals.jsonl", [self.approval, self.approval])
        with self.assertRaises(ValueError):
            approved_assets(self.state)

if __name__ == "__main__":
    unittest.main()

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).parents[1] / "engine" / "research_engine.py"
SPEC = importlib.util.spec_from_file_location("research_engine", MODULE_PATH)
engine = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(engine)


class ResearchEngineTests(unittest.TestCase):
    def test_arxiv_versions_deduplicate(self):
        a = {"arxiv_id": "2310.11511v1"}
        b = {"arxiv_id": "2310.11511v4"}
        self.assertEqual(engine.source_id(a), engine.source_id(b))

    def test_github_identity_is_case_insensitive(self):
        self.assertEqual(
            engine.source_id({"repository": "Owner/Repo"}),
            engine.source_id({"repository": "owner/repo"}),
        )

    def test_claims_are_review_candidates_with_source_locator(self):
        source = {
            "source_id": "src-a", "source_type": "paper",
            "url": "https://example.org/paper", "snapshot_locator": "abstract",
        }
        text = "We propose a retrieval method that improves grounded response quality under a fixed evidence budget."
        claims = engine.extract_claims(source, text, "R-test")
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0]["review_status"], "needs_review")
        self.assertEqual(claims[0]["evidence"]["source_locator"], "abstract:sentence-1")

    def test_contradiction_detection_only_flags_candidates(self):
        claims = [
            {"claim_id": "a", "research_id": "R-test", "source_id": "s1",
             "claim_text": "Our retrieval method improves answer quality on the benchmark."},
            {"claim_id": "b", "research_id": "R-test", "source_id": "s2",
             "claim_text": "Our retrieval method degrades answer quality on the benchmark."},
        ]
        pairs = engine.find_contradictions(claims)
        self.assertEqual(len(pairs), 1)
        self.assertEqual(pairs[0]["review_status"], "needs_review")

    def test_review_gate_blocks_unreviewed_claim(self):
        with tempfile.TemporaryDirectory() as temp:
            store = Path(temp)
            (store / "sources.jsonl").write_text(json.dumps({"source_id": "s1"}) + "\n")
            (store / "claims.jsonl").write_text(json.dumps({
                "claim_id": "c1", "research_id": "R-test", "source_id": "s1",
                "review_status": "needs_review",
                "evidence": {"source_id": "s1", "source_url": "https://example.org", "source_locator": "p1"},
            }) + "\n")
            (store / "contradictions.jsonl").write_text("")
            self.assertEqual(engine.validate_report("R-test", store)["status"], "blocked")

    def test_review_gate_requires_reviewer_timestamp_and_rationale(self):
        with tempfile.TemporaryDirectory() as temp:
            store = Path(temp)
            (store / "sources.jsonl").write_text(json.dumps({"source_id": "s1"}) + "\n")
            (store / "claims.jsonl").write_text(json.dumps({
                "claim_id": "c1", "research_id": "R-test", "source_id": "s1",
                "review_status": "supported",
                "evidence": {"source_id": "s1", "source_url": "https://example.org", "source_locator": "p1"},
            }) + "\n")
            (store / "contradictions.jsonl").write_text("")
            result = engine.validate_report("R-test", store)
            self.assertEqual(result["status"], "blocked")
            self.assertTrue(any(x["code"] == "claim_review_incomplete" for x in result["findings"]))

    def test_review_updates_record_and_report(self):
        with tempfile.TemporaryDirectory() as temp:
            store = Path(temp)
            (store / "sources.jsonl").write_text(json.dumps({
                "source_id": "s1", "research_ids": ["R-test"], "title": "Test",
                "url": "https://example.org", "source_type": "paper",
            }) + "\n")
            (store / "claims.jsonl").write_text(json.dumps({
                "claim_id": "c1", "research_id": "R-test", "source_id": "s1",
                "claim_text": "A test claim.", "review_status": "needs_review",
                "evidence": {"source_id": "s1", "source_url": "https://example.org", "source_locator": "p1"},
            }) + "\n")
            (store / "contradictions.jsonl").write_text("")
            (store / "runs.jsonl").write_text(json.dumps({"research_id": "R-test", "topic": "test"}) + "\n")
            engine.review_item(store, "claims.jsonl", "claim_id", "c1", "supported",
                               engine.CLAIM_STATUSES, "reviewer", "Checked against the cited source.")
            result = engine.validate_report("R-test", store)
            self.assertEqual(result["status"], "accepted")
            self.assertFalse(result["publishing_enabled"])
            self.assertTrue((store / "reports" / "R-test.md").is_file())

    def test_snapshot_checksum_tampering_blocks_acceptance(self):
        with tempfile.TemporaryDirectory() as temp:
            store = Path(temp)
            snapshot = store / "snapshot.txt"
            snapshot.write_text("original")
            (store / "sources.jsonl").write_text(json.dumps({
                "source_id": "s1", "snapshot_path": "snapshot.txt",
                "snapshot_sha256": engine.hashlib.sha256(b"original").hexdigest(),
            }) + "\n")
            (store / "claims.jsonl").write_text(json.dumps({
                "claim_id": "c1", "research_id": "R-test", "review_status": "supported",
                "reviewer": "reviewer", "reviewed_at": "2026-01-01T00:00:00Z",
                "review_notes": "reviewed",
                "evidence": {"source_id": "s1", "source_url": "https://example.org", "source_locator": "p1"},
            }) + "\n")
            (store / "contradictions.jsonl").write_text("")
            snapshot.write_text("tampered")
            result = engine.validate_report("R-test", store)
            self.assertEqual(result["status"], "blocked")
            self.assertTrue(any(x["code"] == "snapshot_integrity_failure" for x in result["findings"]))


if __name__ == "__main__":
    unittest.main()

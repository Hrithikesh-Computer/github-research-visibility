import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).parents[1]
SPEC = importlib.util.spec_from_file_location("evidence_content", ROOT / "scripts" / "generate_evidence_content.py")
CONTENT = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(CONTENT)


class EvidenceContentTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "schema_version": 1,
            "generator_version": "evidence_content_v1",
            "selection": {
                "visibility": "public",
                "lifecycle_statuses": ["observed", "author_reviewed"],
                "categories": ["architecture", "reliability"],
                "lookback_days": 30,
                "max_changes_per_run": 3,
                "require_complete_evidence_lineage": True
            },
            "formats": list(CONTENT.FORMATS),
            "editorial_policy": {
                "only_source_supported_claims": True,
                "private_sources_allowed": False,
                "direct_publish": False
            }
        }
        self.repos = {"schema_version": 1, "owner": "octocat", "repositories": [
            {"full_name": "octocat/agents", "visibility": "public", "enabled": True},
            {"full_name": "octocat/private", "visibility": "private", "enabled": True}
        ]}
        self.project = {"schema_version": 1, "project_id": "agents", "name": "Agent Systems",
                        "repository": "octocat/agents", "description": "Curated project description.",
                        "project_kind": "engineering", "source": "curated_knowledge_map", "record_status": "configured"}
        self.evidence = [
            {"schema_version": 1, "id": "ev-1", "evidence_type": "commit_message",
             "source_url": "https://github.com/octocat/agents/commit/abcdef1234567",
             "source_ref": "event:1", "observed_at": "2026-12-18T10:00:00Z",
             "excerpt": "Add explicit agent state contract.", "content_sha256": "a" * 64,
             "verification_status": "observed", "supports_claim_ids": [], "collector_version": "test"},
            {"schema_version": 1, "id": "ev-2", "evidence_type": "other",
             "source_url": "https://github.com/octocat/agents/commit/abcdef1234567",
             "source_ref": "1:src/agent.py", "observed_at": "2026-12-18T10:00:00Z",
             "excerpt": "GitHub reported changed path src/agent.py.", "content_sha256": "b" * 64,
             "verification_status": "observed", "supports_claim_ids": [], "collector_version": "test"}
        ]
        self.change = {
            "schema_version": 2, "id": "change-1",
            "repository": {"full_name": "octocat/agents", "visibility": "public"},
            "source": {"commit_sha": "abcdef1234567", "url": "https://github.com/octocat/agents/commit/abcdef1234567"},
            "observed_at": "2026-12-18T10:00:00Z", "category": "architecture",
            "classification": {"method": "rule_based_v1", "matched_signals": ["agent"]},
            "collection_limits": {"files_collected": 1, "files_truncated": False},
            "observations": [
                {"text": "GitHub recorded commit source: Add explicit agent state contract.", "evidence_ids": ["ev-1"]},
                {"text": "GitHub reported changed path src/agent.py.", "evidence_ids": ["ev-2"]}
            ],
            "interpretation": {"status": "inferred", "summary": "Rule-based category only.", "alternatives": [],
                               "open_questions": ["Why was the state contract changed?"]},
            "validation": {"tests_observed": "no", "tests_executed": "unknown", "tests_passed": "unknown",
                           "benchmarks_executed": "unknown", "security_review": "unknown", "validation_evidence_ids": []},
            "evidence_ids": ["ev-1", "ev-2"], "confidence": 0.35, "lifecycle_status": "observed"
        }

    def inputs(self, root, changes=None, evidence=None):
        knowledge, state, output = root / "knowledge", root / "state", root / "out"
        knowledge.mkdir(parents=True)
        state.mkdir()
        (root / "content.json").write_text(json.dumps(self.config), encoding="utf-8")
        (root / "repos.json").write_text(json.dumps(self.repos), encoding="utf-8")
        (knowledge / "knowledge_projects.jsonl").write_text(json.dumps(self.project) + "\n", encoding="utf-8")
        (state / "engineering_changes.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in ([self.change] if changes is None else changes)), encoding="utf-8")
        (state / "evidence.jsonl").write_text(
            "".join(json.dumps(row) + "\n" for row in (self.evidence if evidence is None else evidence)), encoding="utf-8")
        return root / "content.json", root / "repos.json", knowledge, state, output

    def run_build(self, root, changes=None, evidence=None):
        args = self.inputs(root, changes, evidence)
        return CONTENT.build(*args, generated_at="2026-12-18T12:00:00Z"), args

    def test_generates_six_draft_formats_with_claim_lineage(self):
        with tempfile.TemporaryDirectory() as temp:
            (assets, claims, approvals, summary), _ = self.run_build(Path(temp))
        self.assertEqual(len(assets), 6)
        self.assertEqual({row["content_type"] for row in assets}, set(CONTENT.FORMATS))
        self.assertTrue(all(row["status"] == "draft_requires_review" for row in assets))
        self.assertTrue(all(row["state"] == "draft" for row in approvals))
        self.assertTrue(all(row["evidence_ids"] and row["source_urls"] for row in claims))
        self.assertFalse(summary["direct_publish"])

    def test_unknown_tests_are_not_claimed_as_passed(self):
        with tempfile.TemporaryDirectory() as temp:
            (assets, _, _, _), args = self.run_build(Path(temp))
            manifest = [json.loads(line) for line in (args[4] / "content_assets.jsonl").read_text().splitlines()]
            item = next(row for row in manifest if row["content_type"] == "technical_note")
            body = (args[4] / item["body_file"]).read_text()
        self.assertIn("Tests passed: unknown", body)
        self.assertIn("does not establish successful tests", body)

    def test_private_repository_change_is_excluded(self):
        private = json.loads(json.dumps(self.change))
        private["id"] = "private-change"
        private["repository"] = {"full_name": "octocat/private", "visibility": "private"}
        with tempfile.TemporaryDirectory() as temp:
            (assets, _, _, summary), _ = self.run_build(Path(temp), [self.change, private])
        self.assertEqual(summary["eligible_changes"], 1)
        self.assertTrue(all(row["source_change_ids"] == ["change-1"] for row in assets))

    def test_missing_evidence_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "missing evidence"):
                self.run_build(Path(temp), evidence=[self.evidence[0]])

    def test_inferred_evidence_is_not_promoted(self):
        evidence = [dict(row) for row in self.evidence]
        evidence[1]["verification_status"] = "inferred"
        with tempfile.TemporaryDirectory() as temp:
            (assets, claims, _, summary), _ = self.run_build(Path(temp), evidence=evidence)
        self.assertEqual(assets, [])
        self.assertEqual(claims, [])
        self.assertEqual(summary["content_assets"], 0)

    def test_revision_change_stales_previous_approval(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (first, args) = self.run_build(root)
            assets, _, approvals, _ = first
            output = args[4]
            approved = dict(approvals[0])
            approved["state"] = "approved"
            approved["reviewer"] = "author"
            CONTENT.write_jsonl(output / "content_approvals.jsonl", [approved])
            CONTENT.build(*args, generated_at="2026-12-18T12:01:00Z")
            updated = json.loads(json.dumps(self.change))
            updated["observations"][0]["text"] += " Revised wording."
            (args[3] / "engineering_changes.jsonl").write_text(json.dumps(updated) + "\n", encoding="utf-8")
            _, _, after, _ = CONTENT.build(*args, generated_at="2026-12-18T12:02:00Z")
            matching = [row for row in after if row["asset_id"] == assets[0]["asset_id"]]
        self.assertTrue(any(row["state"] == "stale" for row in matching))
        self.assertTrue(any(row["state"] == "draft" for row in matching))

    def test_direct_publish_configuration_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            args = self.inputs(Path(temp))
            config = json.loads(args[0].read_text())
            config["editorial_policy"]["direct_publish"] = True
            args[0].write_text(json.dumps(config), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "Direct publishing is forbidden"):
                CONTENT.build(*args)

    def test_unsupported_format_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            args = self.inputs(Path(temp))
            config = json.loads(args[0].read_text())
            config["formats"] = ["publish_now"]
            args[0].write_text(json.dumps(config), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "supported formats"):
                CONTENT.build(*args)


    def test_duplicate_source_title_is_normalized(self):
        self.assertEqual(
            CONTENT.normalize_title("Add profile CI and evidence workflows Add profile CI and evidence workflows"),
            "Add profile CI and evidence workflows",
        )

    def test_housekeeping_only_changes_are_excluded(self):
        change = {"evidence_ids": ["ev-1", "ev-2"]}
        evidence = {
            "ev-1": {"source_ref": "abc1234:.gitignore", "excerpt": "GitHub reported changed path .gitignore (status=added, additions=2, deletions=0)."},
            "ev-2": {"source_ref": "abc1234:scripts/__pycache__/module.pyc", "excerpt": "GitHub reported changed path scripts/__pycache__/module.pyc (status=removed, additions=0, deletions=12)."},
        }
        self.assertFalse(CONTENT.is_editorially_useful(change, evidence, {}))

    def test_substantive_changes_are_retained_with_housekeeping(self):
        change = {"evidence_ids": ["ev-1", "ev-2"]}
        evidence = {
            "ev-1": {"source_ref": "abc1234:README.md", "excerpt": "GitHub reported changed path README.md (status=modified, additions=2, deletions=1)."},
            "ev-2": {"source_ref": "abc1234:src/agent.py", "excerpt": "GitHub reported changed path src/agent.py (status=modified, additions=20, deletions=4)."},
        }
        self.assertTrue(CONTENT.is_editorially_useful(change, evidence, {}))

    def test_social_formats_are_not_identical_generic_templates(self):
        claims = [
            {"statement": "GitHub recorded a workflow file addition.", "evidence_ids": ["ev-1"],
             "source_urls": ["https://github.com/octocat/agents/commit/abcdef1234567"]},
            {"statement": "GitHub recorded a test file addition.", "evidence_ids": ["ev-2"],
             "source_urls": ["https://github.com/octocat/agents/commit/abcdef1234567"]},
        ]
        change = self.change
        linkedin = CONTENT.render("linkedin_post", change, "Agent Systems", "Add CI workflows", claims)
        x_thread = CONTENT.render("x_thread", change, "Agent Systems", "Add CI workflows", claims)
        carousel = CONTENT.render("instagram_carousel", change, "Agent Systems", "Add CI workflows", claims)
        self.assertIn("What I cannot claim", linkedin)
        self.assertIn("1/5", x_thread)
        self.assertIn("Slide 1", carousel)
        self.assertNotEqual(linkedin, x_thread)
        self.assertNotEqual(x_thread, carousel)


if __name__ == "__main__":
    unittest.main()

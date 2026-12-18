import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).parents[1]
SPEC = importlib.util.spec_from_file_location("living_portfolio", ROOT / "scripts" / "build_living_portfolio.py")
PORTFOLIO = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PORTFOLIO)


class LivingPortfolioTests(unittest.TestCase):
    def setUp(self):
        self.portfolio_config = {
            "schema_version": 1,
            "profile_readme_target": "octocat/octocat",
            "profile_headline": "Engineering research",
            "intro": "Documenting technical work.",
            "include_project_kinds": ["engineering", "research"],
            "max_milestones_in_profile": 5,
            "visibility": {
                "allow_public_sources": True,
                "allow_private_sources": False,
                "publish_directly": False
            }
        }
        self.repository_config = {
            "schema_version": 1,
            "owner": "octocat",
            "repositories": [
                {"full_name": "octocat/agents", "visibility": "public", "enabled": True},
                {"full_name": "octocat/private", "visibility": "private", "enabled": True}
            ]
        }
        self.projects = [
            {"schema_version": 1, "project_id": "agents", "name": "Agent Systems",
             "repository": "octocat/agents", "description": "Reliable agent systems.",
             "project_kind": "engineering", "source": "curated_knowledge_map", "record_status": "configured"},
            {"schema_version": 1, "project_id": "private", "name": "Private Work",
             "repository": "octocat/private", "description": "Private project.",
             "project_kind": "engineering", "source": "curated_knowledge_map", "record_status": "configured"}
        ]
        self.topics = [
            {"schema_version": 1, "topic_id": "agents-topic", "name": "Agent Systems",
             "description": "Agents", "matching_terms": ["agent"], "matching_method": "normalized_phrase_match_v1",
             "record_status": "configured"}
        ]
        self.evidence = [{
            "schema_version": 1, "id": "ev-1", "evidence_type": "commit_message",
            "source_url": "https://github.com/octocat/agents/commit/abcdef1",
            "source_ref": "event:1", "observed_at": "2026-12-18T10:00:00Z",
            "excerpt": "Add agent state", "content_sha256": "a" * 64,
            "verification_status": "observed", "supports_claim_ids": [], "collector_version": "test"
        }]
        self.changes = [{
            "schema_version": 2, "id": "change-1",
            "repository": {"full_name": "octocat/agents", "visibility": "public"},
            "source": {"commit_sha": "abcdef1234567", "url": "https://github.com/octocat/agents/commit/abcdef1234567"},
            "observed_at": "2026-12-18T10:00:00Z", "category": "architecture",
            "classification": {"method": "rule_based_v1", "matched_signals": ["agent"]},
            "collection_limits": {"files_collected": 1, "files_truncated": False},
            "observations": [{"text": "Agent state change", "evidence_ids": ["ev-1"]}],
            "interpretation": {"status": "inferred", "summary": "Agent state", "alternatives": [], "open_questions": []},
            "validation": {"tests_observed": "no", "tests_executed": "unknown", "tests_passed": "unknown",
                           "benchmarks_executed": "unknown", "security_review": "unknown", "validation_evidence_ids": []},
            "evidence_ids": ["ev-1"], "confidence": 0.35, "lifecycle_status": "observed"
        }]
        self.milestones = [{
            "schema_version": 1, "milestone_id": "milestone-1", "project_id": "agents",
            "repository": "octocat/agents", "milestone_type": "engineering_change",
            "title": "Agent state change", "occurred_at": "2026-12-18T10:00:00Z",
            "time_basis": "observed_time", "source_url": "https://github.com/octocat/agents/commit/abcdef1234567",
            "evidence_ids": ["ev-1"], "status": "observed"
        }]
        self.links = [
            {"schema_version": 1, "link_id": "link-1", "source_type": "project", "source_id": "agents",
             "relation": "associated_with", "target_type": "research_topic", "target_id": "agents-topic",
             "evidence_ids": ["ev-1"], "derivation": "rule_based_v1", "status": "inferred"},
            {"schema_version": 1, "link_id": "link-2", "source_type": "engineering_change", "source_id": "change-1",
             "relation": "supports_topic", "target_type": "research_topic", "target_id": "agents-topic",
             "evidence_ids": ["ev-1"], "derivation": "rule_based_v1", "status": "inferred"}
        ]

    def write_inputs(self, root, milestones=None, evidence=None):
        root.mkdir(parents=True, exist_ok=True)
        knowledge = root / "knowledge"
        state = root / "state"
        knowledge.mkdir()
        state.mkdir()
        (root / "portfolio.json").write_text(json.dumps(self.portfolio_config), encoding="utf-8")
        (root / "repositories.json").write_text(json.dumps(self.repository_config), encoding="utf-8")
        records = {
            knowledge / "knowledge_projects.jsonl": self.projects,
            knowledge / "knowledge_topics.jsonl": self.topics,
            knowledge / "knowledge_links.jsonl": self.links,
            knowledge / "milestones.jsonl": self.milestones if milestones is None else milestones,
            state / "evidence.jsonl": self.evidence if evidence is None else evidence,
            state / "engineering_changes.jsonl": self.changes
        }
        for path, values in records.items():
            path.write_text("".join(json.dumps(value) + "\n" for value in values), encoding="utf-8")
        return root / "portfolio.json", root / "repositories.json", knowledge, state

    def test_builds_public_only_profile_and_project_summaries(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pconfig, rconfig, knowledge, state = self.write_inputs(root)
            snapshot, readme = PORTFOLIO.build_portfolio(
                pconfig, rconfig, knowledge, state, root / "out",
                generated_at="2026-12-18T12:00:00Z"
            )
            summary = json.loads((root / "out" / "portfolio_summary.json").read_text())
        self.assertEqual(len(snapshot["projects"]), 1)
        self.assertEqual(snapshot["projects"][0]["repository"], "octocat/agents")
        self.assertNotIn("Private Work", readme)
        self.assertIn("https://github.com/octocat/agents/commit/abcdef1234567", readme)
        self.assertEqual(summary["direct_publish"], False)

    def test_private_source_cannot_be_enabled(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.portfolio_config["visibility"]["allow_private_sources"] = True
            pconfig, rconfig, knowledge, state = self.write_inputs(root)
            with self.assertRaisesRegex(RuntimeError, "Private portfolio sources are not supported"):
                PORTFOLIO.build_portfolio(pconfig, rconfig, knowledge, state)

    def test_direct_publish_flag_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.portfolio_config["visibility"]["publish_directly"] = True
            pconfig, rconfig, knowledge, state = self.write_inputs(root)
            with self.assertRaisesRegex(RuntimeError, "Direct publishing is forbidden"):
                PORTFOLIO.build_portfolio(pconfig, rconfig, knowledge, state)

    def test_missing_evidence_lineage_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pconfig, rconfig, knowledge, state = self.write_inputs(root, evidence=[])
            with self.assertRaisesRegex(ValueError, "missing evidence IDs"):
                PORTFOLIO.build_portfolio(pconfig, rconfig, knowledge, state)

    def test_missing_evidence_in_knowledge_link_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pconfig, rconfig, knowledge, state = self.write_inputs(root)
            bad_links = [dict(self.links[0], evidence_ids=["missing-evidence"]), self.links[1]]
            (knowledge / "knowledge_links.jsonl").write_text(
                "".join(json.dumps(item) + "\n" for item in bad_links), encoding="utf-8"
            )
            with self.assertRaisesRegex(ValueError, "Knowledge link .* references missing evidence IDs"):
                PORTFOLIO.build_portfolio(pconfig, rconfig, knowledge, state)

    def test_profile_milestones_are_bounded(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.portfolio_config["max_milestones_in_profile"] = 0
            pconfig, rconfig, knowledge, state = self.write_inputs(root)
            snapshot, readme = PORTFOLIO.build_portfolio(pconfig, rconfig, knowledge, state)
        self.assertEqual(snapshot["milestones"], [])
        self.assertNotIn("Selected observed milestones:", readme)

    def test_repeated_builds_are_deterministic_for_fixed_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            pconfig, rconfig, knowledge, state = self.write_inputs(root)
            out = root / "out"
            PORTFOLIO.build_portfolio(pconfig, rconfig, knowledge, state, out, generated_at="2026-12-18T12:00:00Z")
            first = (out / "profile_README.generated.md").read_bytes()
            PORTFOLIO.build_portfolio(pconfig, rconfig, knowledge, state, out, generated_at="2026-12-18T12:00:00Z")
            second = (out / "profile_README.generated.md").read_bytes()
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()

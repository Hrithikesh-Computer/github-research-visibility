import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "scripts" / "build_engineering_knowledge.py"
SPEC = importlib.util.spec_from_file_location("engineering_knowledge", SCRIPT)
KNOWLEDGE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(KNOWLEDGE)


class EngineeringKnowledgeTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "schema_version": 1,
            "projects": [
                {
                    "project_id": "agentic",
                    "name": "Agentic Systems",
                    "repository": "octocat/agents",
                    "description": "Agent system engineering",
                    "project_kind": "engineering"
                },
                {
                    "project_id": "resilience",
                    "name": "LLM Resilience",
                    "repository": "octocat/resilience",
                    "description": "LLM API reliability",
                    "project_kind": "engineering"
                }
            ],
            "research_topics": [
                {
                    "topic_id": "agentic-systems",
                    "name": "Agentic Systems",
                    "description": "Agent orchestration",
                    "matching_terms": ["agent", "orchestration", "tool handoff"]
                },
                {
                    "topic_id": "llm-reliability",
                    "name": "LLM Reliability",
                    "description": "Retries and timeouts",
                    "matching_terms": ["llm", "retry", "timeout", "backoff"]
                },
                {
                    "topic_id": "architecture-contracts",
                    "name": "Architecture Contracts",
                    "description": "Interfaces and decisions",
                    "matching_terms": ["architecture", "contract", "interface", "adr"]
                }
            ],
            "rules": {
                "matching_method": "normalized_phrase_match_v1",
                "pattern_minimum_distinct_changes": 2,
                "pattern_minimum_distinct_repositories": 2,
                "decision_candidate_categories": ["architecture"],
                "max_open_questions_per_change": 10
            }
        }
        self.evidence = [
            {
                "schema_version": 1,
                "id": "evidence-1",
                "evidence_type": "commit_message",
                "source_url": "https://github.com/octocat/agents/commit/abcdef1",
                "source_ref": "event:abc",
                "observed_at": "2026-12-18T10:00:00Z",
                "excerpt": "Agent orchestration retry contract",
                "content_sha256": "a" * 64,
                "verification_status": "observed",
                "supports_claim_ids": [],
                "collector_version": "test"
            },
            {
                "schema_version": 1,
                "id": "evidence-2",
                "evidence_type": "commit_message",
                "source_url": "https://github.com/octocat/resilience/commit/abcdef2",
                "source_ref": "event:def",
                "observed_at": "2026-12-18T10:00:00Z",
                "excerpt": "LLM retry timeout backoff",
                "content_sha256": "b" * 64,
                "verification_status": "observed",
                "supports_claim_ids": [],
                "collector_version": "test"
            }
        ]
        self.changes = [
            {
                "schema_version": 2,
                "id": "change-1",
                "repository": {"full_name": "octocat/agents", "visibility": "public"},
                "source": {
                    "commit_sha": "abcdef1234567",
                    "url": "https://github.com/octocat/agents/commit/abcdef1234567",
                    "author_date": "2026-12-17T08:00:00Z"
                },
                "observed_at": "2026-12-18T10:00:00Z",
                "category": "architecture",
                "classification": {"method": "rule_based_v1", "matched_signals": ["matched:agent"]},
                "collection_limits": {"files_collected": 1, "files_truncated": False},
                "observations": [{"text": "GitHub recorded commit source: Agent orchestration contract", "evidence_ids": ["evidence-1"]}],
                "interpretation": {
                    "status": "inferred",
                    "summary": "Rule-based triage found agent orchestration and contract signals",
                    "alternatives": [],
                    "open_questions": ["Why was the agent contract changed?", "Were tests executed?"]
                },
                "validation": {
                    "tests_observed": "yes",
                    "tests_executed": "unknown",
                    "tests_passed": "unknown",
                    "benchmarks_executed": "unknown",
                    "security_review": "unknown",
                    "validation_evidence_ids": []
                },
                "evidence_ids": ["evidence-1"],
                "confidence": 0.35,
                "lifecycle_status": "observed"
            },
            {
                "schema_version": 2,
                "id": "change-2",
                "repository": {"full_name": "octocat/resilience", "visibility": "public"},
                "source": {
                    "commit_sha": "abcdef2234567",
                    "url": "https://github.com/octocat/resilience/commit/abcdef2234567"
                },
                "observed_at": "2026-12-18T11:00:00Z",
                "category": "reliability",
                "classification": {"method": "rule_based_v1", "matched_signals": ["matched:retry"]},
                "collection_limits": {"files_collected": 1, "files_truncated": False},
                "observations": [{"text": "GitHub recorded commit source: LLM retry timeout backoff", "evidence_ids": ["evidence-2"]}],
                "interpretation": {
                    "status": "inferred",
                    "summary": "Rule-based triage found LLM retry timeout backoff signals",
                    "alternatives": [],
                    "open_questions": ["Why was the API retry policy changed?"]
                },
                "validation": {
                    "tests_observed": "no",
                    "tests_executed": "unknown",
                    "tests_passed": "unknown",
                    "benchmarks_executed": "unknown",
                    "security_review": "unknown",
                    "validation_evidence_ids": []
                },
                "evidence_ids": ["evidence-2"],
                "confidence": 0.35,
                "lifecycle_status": "observed"
            }
        ]

    def _write_inputs(self, root, changes=None, evidence=None, events=None):
        (root / "state").mkdir()
        (root / "config.json").write_text(json.dumps(self.config), encoding="utf-8")
        for name, records in (
            ("engineering_changes.jsonl", changes if changes is not None else self.changes),
            ("evidence.jsonl", evidence if evidence is not None else self.evidence),
            ("events.jsonl", events if events is not None else []),
        ):
            (root / "state" / name).write_text(
                "".join(json.dumps(item) + "\n" for item in records),
                encoding="utf-8"
            )

    def test_maps_changes_to_curated_projects_and_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._write_inputs(root)
            output, summary = KNOWLEDGE.build_knowledge(root / "config.json", root / "state")
        self.assertEqual(summary["output_counts"]["projects"], 2)
        project_links = [x for x in output["links"] if x["relation"] == "contains_change"]
        self.assertEqual(len(project_links), 2)
        evidence_links = [x for x in output["links"] if x["relation"] == "supported_by"]
        self.assertEqual(len(evidence_links), 2)
        self.assertTrue(all(x["evidence_ids"] for x in evidence_links))

    def test_links_topics_with_explainable_matched_terms(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._write_inputs(root)
            output, _ = KNOWLEDGE.build_knowledge(root / "config.json", root / "state")
        links = [x for x in output["links"] if x["relation"] == "supports_topic"]
        self.assertTrue(any(x["target_id"] == "agentic-systems" for x in links))
        self.assertTrue(any(x["target_id"] == "llm-reliability" for x in links))

    def test_decision_candidates_are_not_author_confirmed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._write_inputs(root)
            output, _ = KNOWLEDGE.build_knowledge(root / "config.json", root / "state")
        self.assertEqual(len(output["decisions"]), 1)
        self.assertEqual(output["decisions"][0]["status"], "needs_author_confirmation")
        self.assertIn("does not by itself establish", output["decisions"][0]["candidate_statement"])

    def test_open_questions_are_deduplicated_by_project_and_question(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            duplicate = {
                **self.changes[0],
                "id": "change-3",
                "source": {"commit_sha": "abcdef3234567", "url": "https://github.com/octocat/agents/commit/abcdef3234567"},
                "evidence_ids": ["evidence-1"]
            }
            self._write_inputs(root, changes=self.changes + [duplicate])
            output, _ = KNOWLEDGE.build_knowledge(root / "config.json", root / "state")
        matching = [x for x in output["questions"] if x["question"] == "Why was the agent contract changed?"]
        self.assertEqual(len(matching), 1)
        self.assertEqual(set(matching[0]["change_ids"]), {"change-1", "change-3"})

    def test_recurring_pattern_requires_multiple_repositories(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._write_inputs(root)
            output, _ = KNOWLEDGE.build_knowledge(root / "config.json", root / "state")
        self.assertTrue(any(x["topic_id"] == "llm-reliability" for x in output["patterns"]))

    def test_does_not_create_pattern_from_one_repository_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._write_inputs(root, changes=[self.changes[0]])
            output, _ = KNOWLEDGE.build_knowledge(root / "config.json", root / "state")
        self.assertFalse(output["patterns"])

    def test_build_fails_closed_on_missing_evidence_lineage(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._write_inputs(root, evidence=[])
            with self.assertRaisesRegex(ValueError, "references missing evidence IDs"):
                KNOWLEDGE.build_knowledge(root / "config.json", root / "state")

    def test_build_fails_closed_on_unmapped_repository(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            change = {**self.changes[0], "repository": {"full_name": "octocat/unmapped", "visibility": "public"}}
            self._write_inputs(root, changes=[change])
            with self.assertRaisesRegex(ValueError, "No project mapping configured"):
                KNOWLEDGE.build_knowledge(root / "config.json", root / "state")

    def test_release_and_merged_pr_events_create_observed_milestones(self):
        release_event = {
            "event_id": "release:" + "a" * 64,
            "event_type": "release",
            "repository": "octocat/agents",
            "source_id": "42",
            "source_url": "https://github.com/octocat/agents/releases/tag/v1",
            "occurred_at": "2026-12-15T10:00:00Z",
            "observed_at": "2026-12-18T10:00:00Z",
            "title": "v1",
            "attributes": {}
        }
        merge_event = {
            "event_id": "pull_request:" + "b" * 64,
            "event_type": "pull_request",
            "repository": "octocat/resilience",
            "source_id": "7",
            "source_url": "https://github.com/octocat/resilience/pull/7",
            "occurred_at": "2026-12-14T10:00:00Z",
            "observed_at": "2026-12-18T10:00:00Z",
            "title": "Improve retries",
            "attributes": {"merged_at": "2026-12-14T11:00:00Z"}
        }
        for event in (release_event, merge_event):
            excerpt = event["title"]
            self.evidence.append({
                "schema_version": 1,
                "id": KNOWLEDGE.stable_id("evidence", event["event_id"], "event"),
                "evidence_type": "release" if event["event_type"] == "release" else "pull_request",
                "source_url": event["source_url"],
                "source_ref": "event:" + event["event_id"],
                "observed_at": event["observed_at"],
                "excerpt": excerpt,
                "content_sha256": "c" * 64,
                "verification_status": "observed",
                "supports_claim_ids": [],
                "collector_version": "test"
            })
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._write_inputs(root, events=[release_event, merge_event])
            output, _ = KNOWLEDGE.build_knowledge(root / "config.json", root / "state")
        types = {x["milestone_type"] for x in output["milestones"]}
        self.assertIn("release_observed", types)
        self.assertIn("pull_request_merged", types)

    def test_outputs_are_deterministic_and_written_as_snapshots(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self._write_inputs(root)
            out_dir = root / "knowledge"
            first, first_summary = KNOWLEDGE.build_knowledge(root / "config.json", root / "state", out_dir)
            first_bytes = (out_dir / "knowledge_links.jsonl").read_bytes()
            second, second_summary = KNOWLEDGE.build_knowledge(root / "config.json", root / "state", out_dir)
            second_bytes = (out_dir / "knowledge_links.jsonl").read_bytes()
        self.assertEqual(first, second)
        self.assertEqual(first_summary, second_summary)
        self.assertEqual(first_bytes, second_bytes)

    def test_topic_match_is_whole_phrase_not_substring(self):
        topic = {"matching_terms": ["agent", "retry"]}
        self.assertEqual(
            KNOWLEDGE.find_topic_matches("pagination and agents? retries?", topic),
            []
        )


if __name__ == "__main__":
    unittest.main()

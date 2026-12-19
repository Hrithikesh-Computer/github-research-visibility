import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "scripts" / "analyze_engineering_changes.py"
import sys
sys.path.insert(0, str(ROOT / "scripts"))
SPEC = importlib.util.spec_from_file_location("engineering_analysis", SCRIPT)
ANALYSIS = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ANALYSIS)


class FakeApi:
    def __init__(self, responses=None):
        self.responses = responses or {}
        self.calls = []

    def get(self, repo, path):
        self.calls.append(path)
        for key, value in self.responses.items():
            if key in path:
                return value
        return None


class EngineeringAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.repo = {
            "full_name": "octocat/example",
            "visibility": "public",
            "enabled": True,
        }
        self.event = {
            "schema_version": 1,
            "event_id": "commit:" + "a" * 64,
            "event_type": "commit",
            "repository": "octocat/example",
            "source_id": "abcdef1234567890",
            "source_version": "abcdef1234567890",
            "source_url": "https://github.com/octocat/example/commit/abcdef1234567890",
            "occurred_at": "2026-12-18T09:00:00Z",
            "observed_at": "2026-12-18T09:01:00Z",
            "title": "Harden retry handling",
            "summary": "Harden retry handling",
            "author_login": "octocat",
            "attributes": {"commit_sha": "abcdef1234567890"},
        }

    def test_private_registry_requires_explicit_enablement_and_read_token(self):
        config = {
            "schema_version": 1,
            "repositories": [{
                "full_name": "octocat/private",
                "visibility": "private",
                "enabled": True
            }]
        }
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "repositories.json"
            path.write_text(json.dumps(config), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "Private repository analysis is disabled"):
                ANALYSIS.load_registry(path)
            config["private_repository_ingestion"] = {
                "enabled": True,
                "require_explicit_allowlist": True
            }
            path.write_text(json.dumps(config), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "requires GITHUB_REPOSITORY_READ_TOKEN"):
                ANALYSIS.load_registry(path)
            repositories = ANALYSIS.load_registry(path, read_token="read-only-token")
        self.assertIn("octocat/private", repositories)

    def test_public_analysis_api_uses_workflow_token(self):
        headers = ANALYSIS.api_headers_for_repo(
            {"full_name": "octocat/public", "visibility": "public"},
            read_token="private-only-token",
            public_token="workflow-token",
        )
        self.assertEqual(headers["Authorization"], "Bearer workflow-token")

    def test_private_analysis_api_still_requires_dedicated_read_token(self):
        with self.assertRaisesRegex(RuntimeError, "GITHUB_REPOSITORY_READ_TOKEN"):
            ANALYSIS.api_headers_for_repo(
                {"full_name": "octocat/private", "visibility": "private"},
                read_token=None,
                public_token="workflow-token",
            )

    def test_retry_commit_is_classified_as_reliability(self):
        fake = FakeApi({"/commits/": {
            "files": [
                {
                    "filename": "src/retry_policy.py",
                    "status": "modified",
                    "additions": 8,
                    "deletions": 2,
                    "patch": "@@ -1 +1 @@\n- timeout=2\n+ timeout=5"
                },
                {
                    "filename": "tests/test_retry_policy.py",
                    "status": "modified",
                    "additions": 10,
                    "deletions": 0,
                    "patch": "@@ tests"
                }
            ]
        }})
        evidence, change = ANALYSIS.analyze_event(self.event, self.repo, fake.get)
        self.assertEqual(change["category"], "reliability")
        self.assertEqual(change["schema_version"], 2)
        self.assertEqual(change["classification"]["method"], "rule_based_v1")
        self.assertFalse(change["collection_limits"]["files_truncated"])
        self.assertEqual(change["collection_limits"]["files_collected"], 2)
        self.assertEqual(change["validation"]["tests_observed"], "yes")
        self.assertEqual(change["validation"]["tests_executed"], "unknown")
        self.assertEqual(change["validation"]["tests_passed"], "unknown")
        evidence_ids = {item["id"] for item in evidence}
        self.assertTrue(set(change["evidence_ids"]).issubset(evidence_ids))
        for observation in change["observations"]:
            self.assertTrue(set(observation["evidence_ids"]).issubset(evidence_ids))

    def test_pull_request_file_collection_paginates_and_reports_truncation(self):
        seen = []

        def api_get(repo, path):
            seen.append(path)
            page = int(path.split("page=")[-1])
            return [{"filename": f"src/file_{page}_{i}.py"} for i in range(100)]

        files, truncated = ANALYSIS._pull_request_files(
            self.repo, {**self.event, "source_id": "42"}, api_get, max_pages=2
        )
        self.assertEqual(len(files), 200)
        self.assertTrue(truncated)
        self.assertEqual(len(seen), 2)
        self.assertIn("page=2", seen[1])

    def test_pull_request_change_uses_head_commit_url(self):
        event = {
            **self.event,
            "event_type": "pull_request",
            "source_id": "42",
            "source_url": "https://github.com/octocat/example/pull/42",
            "attributes": {"head_sha": "abcdef1234567890"}
        }
        evidence, change = ANALYSIS.analyze_event(event, self.repo, FakeApi().get)
        self.assertEqual(
            change["source"]["url"],
            "https://github.com/octocat/example/commit/abcdef1234567890"
        )
        self.assertEqual(
            change["source"]["pull_request_url"],
            "https://github.com/octocat/example/pull/42"
        )

    def test_documentation_only_is_categorized_as_documentation(self):
        category, signals, method = ANALYSIS.classify_change(
            "Clarify deployment notes",
            ["README.md", "docs/deployment.md"]
        )
        self.assertEqual(category, "documentation")
        self.assertEqual(method, "rule_based_v1")
        self.assertIn("matched:documentation_paths", signals)

    def test_no_source_sha_creates_evidence_but_no_change_record(self):
        event = {**self.event, "event_type": "issue", "source_id": "12"}
        evidence, change = ANALYSIS.analyze_event(event, self.repo, FakeApi().get)
        self.assertEqual(len(evidence), 1)
        self.assertIsNone(change)
        self.assertEqual(evidence[0]["evidence_type"], "issue")

    def test_missing_patch_keeps_observed_file_metadata(self):
        fake = FakeApi({"/commits/": {"files": [{
            "filename": "src/agent.py",
            "status": "added",
            "additions": 10,
            "deletions": 0
        }]}})
        event = {**self.event, "title": "Refactor agent structure"}
        evidence, change = ANALYSIS.analyze_event(event, self.repo, fake.get)
        self.assertEqual(evidence[1]["evidence_type"], "other")
        self.assertIn("No textual patch was returned", evidence[1]["excerpt"])
        self.assertEqual(change["category"], "architecture")

    def test_run_is_idempotent_and_persists_lineage(self):
        config = {
            "schema_version": 1,
            "repositories": [self.repo]
        }
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config_path = root / "repositories.json"
            config_path.write_text(json.dumps(config), encoding="utf-8")
            state = root / "ingestion"
            state.mkdir()
            (state / "events.jsonl").write_text(json.dumps(self.event) + "\n", encoding="utf-8")
            fake = FakeApi({"/commits/": {"files": []}})
            first = ANALYSIS.run_analysis(config_path, state, api_get=fake.get)
            second = ANALYSIS.run_analysis(config_path, state, api_get=fake.get)
            evidence = ANALYSIS.read_jsonl(state / "evidence.jsonl")
            changes = ANALYSIS.read_jsonl(state / "engineering_changes.jsonl")
            processed = ANALYSIS.read_jsonl(state / "processed_events.jsonl")

        self.assertEqual(first["events_processed"], 1)
        self.assertEqual(second["events_processed"], 0)
        self.assertEqual(len(evidence), 1)
        self.assertEqual(len(changes), 1)
        self.assertEqual(len(processed), 1)
        self.assertEqual(changes[0]["evidence_ids"], [evidence[0]["id"]])

    def test_analysis_batch_limit_leaves_remaining_events_pending(self):
        second = {
            **self.event,
            "event_id": "commit:" + "b" * 64,
            "source_id": "bbbbbb1234567890",
            "source_version": "bbbbbb1234567890",
            "source_url": "https://github.com/octocat/example/commit/bbbbbbb1234567890",
        }
        config = {"schema_version": 1, "repositories": [self.repo]}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config_path = root / "repositories.json"
            config_path.write_text(json.dumps(config), encoding="utf-8")
            state = root / "ingestion"
            state.mkdir()
            (state / "events.jsonl").write_text(
                json.dumps(self.event) + "\n" + json.dumps(second) + "\n",
                encoding="utf-8"
            )
            fake = FakeApi({"/commits/": {"files": []}})
            summary = ANALYSIS.run_analysis(config_path, state, api_get=fake.get, max_events=1)
            pending = ANALYSIS.read_jsonl(state / "processed_events.jsonl")
        self.assertEqual(summary["events_processed"], 1)
        self.assertEqual(summary["events_pending"], 1)
        self.assertEqual(len(pending), 1)

    def test_generated_change_record_passes_json_schema(self):
        fake = FakeApi({"/commits/": {"files": []}})
        _, change = ANALYSIS.analyze_event(self.event, self.repo, fake.get)
        ANALYSIS.validate_record(change, "engineering_change.schema.json")

    def test_malformed_engineering_change_fails_schema_validation(self):
        with self.assertRaisesRegex(ValueError, "engineering_change.schema.json validation failed"):
            ANALYSIS.validate_record({"schema_version": 2}, "engineering_change.schema.json")

    def test_append_jsonl_deduplicates_duplicate_ids_within_same_batch(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "events.jsonl"
            record = {"id": "same", "value": 1}
            count = ANALYSIS.append_jsonl_atomic(path, [record, record])
            rows = ANALYSIS.read_jsonl(path)
        self.assertEqual(count, 1)
        self.assertEqual(len(rows), 1)

    def test_event_and_file_evidence_have_stable_ids(self):
        one = ANALYSIS.event_evidence(self.event)
        two = ANALYSIS.event_evidence(self.event)
        self.assertEqual(one["id"], two["id"])

    def test_change_record_has_explicit_unknown_validation(self):
        fake = FakeApi({"/commits/": {"files": []}})
        _, change = ANALYSIS.analyze_event(self.event, self.repo, fake.get)
        self.assertEqual(change["validation"]["tests_executed"], "unknown")
        self.assertEqual(change["validation"]["tests_passed"], "unknown")
        self.assertEqual(change["validation"]["benchmarks_executed"], "unknown")


if __name__ == "__main__":
    unittest.main()

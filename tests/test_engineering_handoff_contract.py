import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "schemas"
REGISTRY = ROOT / "contracts" / "registry.json"


class EngineeringHandoffContractTests(unittest.TestCase):
    def test_registry_references_existing_schemas(self):
        registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
        self.assertEqual(registry["registry_version"], 1)
        ids = [item["contract_id"] for item in registry["contracts"]]
        self.assertEqual(len(ids), len(set(ids)))
        for item in registry["contracts"]:
            self.assertTrue((ROOT / item["schema_path"]).is_file(), item["schema_path"])

    def test_existing_contract_versions_are_preserved(self):
        expected = {
            "engineering_change.schema.json": 2,
            "evidence_record.schema.json": 1,
            "knowledge_link.schema.json": 1,
            "decision_candidate.schema.json": 1,
            "approval_record.schema.json": 1,
            "approval_event.schema.json": 1,
            "github_event.schema.json": 1,
            "engineering_handoff.schema.json": 1,
            "engineering_handoff_v2.schema.json": 2,
        }
        for filename, version in expected.items():
            schema = json.loads((SCHEMAS / filename).read_text(encoding="utf-8"))
            self.assertEqual(schema["properties"]["schema_version"]["const"], version)

    def test_handoff_is_proposal_only_with_explicit_approval_flag(self):
        schema = json.loads((SCHEMAS / "engineering_handoff_v2.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(schema["properties"]["contract_id"]["const"], "engineering_handoff.v2")
        properties = schema["properties"]
        self.assertEqual(properties["approval_required"]["type"], "boolean")
        self.assertEqual(
            properties["authority_ceiling"]["enum"],
            ["L0_observe", "L1_analyse", "L2_propose"],
        )
        self.assertNotIn("L3_execute", properties["authority_ceiling"]["enum"])
        self.assertNotIn("L4_consequential", properties["authority_ceiling"]["enum"])
        self.assertNotIn("execution_request", properties["handoff_type"]["enum"])

    def test_handoff_requires_idempotency_and_evidence_provenance(self):
        schema = json.loads((SCHEMAS / "engineering_handoff_v2.schema.json").read_text(encoding="utf-8"))
        required = set(schema["required"])
        self.assertTrue({"handoff_id", "correlation_id", "idempotency_key", "evidence_ids", "payload_ref", "expires_at", "source_state_revision", "payload_sha256", "attempt"} <= required)

    def test_v2_schema_allows_optional_consumer_lease_metadata(self):
        schema = json.loads((SCHEMAS / "engineering_handoff_v2.schema.json").read_text(encoding="utf-8"))
        properties = schema["properties"]
        self.assertEqual(properties["lease_owner"]["type"], "string")
        self.assertEqual(properties["lease_expires_at"]["format"], "date-time")
        self.assertEqual(properties["lease_generation"]["type"], "integer")
        self.assertNotIn("lease_owner", schema["required"])
        self.assertNotIn("lease_expires_at", schema["required"])
        self.assertNotIn("lease_generation", schema["required"])

    def test_handoff_schema_is_closed_and_draft_2020_12(self):
        schema = json.loads((SCHEMAS / "engineering_handoff_v2.schema.json").read_text(encoding="utf-8"))
        self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertIs(schema["additionalProperties"], False)


if __name__ == "__main__":
    unittest.main()

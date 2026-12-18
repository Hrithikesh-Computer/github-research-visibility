import json
from pathlib import Path
import unittest

SCHEMA_DIR = Path(__file__).parents[1] / "schemas"


class SchemaContractTests(unittest.TestCase):
    def test_all_schema_files_are_valid_json_objects(self):
        schema_files = sorted(SCHEMA_DIR.glob("*.schema.json"))
        self.assertGreaterEqual(len(schema_files), 3)
        for path in schema_files:
            with self.subTest(schema=path.name):
                schema = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
                self.assertEqual(schema["type"], "object")
                self.assertIs(schema["additionalProperties"], False)

    def test_required_fields_exist_in_properties(self):
        for path in sorted(SCHEMA_DIR.glob("*.schema.json")):
            with self.subTest(schema=path.name):
                schema = json.loads(path.read_text(encoding="utf-8"))
                properties = schema["properties"]
                for field in schema["required"]:
                    self.assertIn(field, properties)

    def test_engineering_change_separates_test_presence_execution_and_result(self):
        schema = json.loads((SCHEMA_DIR / "engineering_change.schema.json").read_text(encoding="utf-8"))
        validation = schema["properties"]["validation"]["properties"]
        self.assertIn("tests_observed", validation)
        self.assertIn("tests_executed", validation)
        self.assertIn("tests_passed", validation)

    def test_approval_contract_has_stale_state(self):
        schema = json.loads((SCHEMA_DIR / "approval_record.schema.json").read_text(encoding="utf-8"))
        states = schema["properties"]["state"]["enum"]
        self.assertIn("approved", states)
        self.assertIn("stale", states)
        self.assertIn("asset_revision", schema["required"])
        self.assertIn("evidence_ids", schema["required"])


if __name__ == "__main__":
    unittest.main()

import json
import tempfile
import unittest
from pathlib import Path

from scripts.build_profile_site import build, load_config, load_project_registry


class ProfileSiteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.config = self.root / "profile.json"
        self.config.write_text(json.dumps({
            "schema_version": 1, "name": "Test User", "eyebrow": "Research",
            "headline": "A test headline", "intro": "A short introduction.",
            "focus": [{"title": "Systems", "description": "Reliability."}],
            "projects": [],
            "method": [{"title": "Verify", "description": "Check the evidence."}],
            "links": [{"label": "GitHub", "url": "https://github.com/example"}],
            "disclaimers": ["No production claim."]
        }), encoding="utf-8")
        self.registry = self.root / "registry.json"
        self.relationships = self.root / "relationships.json"
        self.write_registry()
        self.write_relationships()

    def tearDown(self):
        self.tmp.cleanup()

    def write_registry(self, visibility="public"):
        self.registry.write_text(json.dumps({
            "schema_version": 1, "registry_id": "test", "owner": "example",
            "visibility_policy": {
                "public_registry_contains_only_public_repositories": True,
                "private_source_ingestion_enabled": False
            },
            "metadata_contract": {
                "required_fields": ["project_id", "name", "repository", "visibility",
                    "project_kind", "status", "summary", "evidence_url", "limitations"],
                "project_id_pattern": "lowercase-kebab-case", "repository_format": "owner/name",
                "allowed_visibility": ["public"], "status_is_not_evidence_level": True,
                "limitations_required": True
            },
            "projects": [{
                "project_id": "sample", "name": "Sample", "repository": "example/sample",
                "visibility": visibility, "project_kind": "research", "status": "active",
                "summary": "A sample project.", "evidence_url": "https://github.com/example/sample",
                "limitations": ["No production claim."]
            }]
        }), encoding="utf-8")

    def write_relationships(self, target=None):
        self.relationships.write_text(json.dumps({
            "schema_version": 1, "relationship_types": ["complements"],
            "relationships": [{
                "from": "sample", "to": target, "type": "complements",
                "reason": "A test relationship."
            }] if target else []
        }), encoding="utf-8")

    def test_builds_profile_from_canonical_registry(self):
        output = self.root / "site"
        result = build(self.config, None, output, self.registry, self.relationships)
        page = (output / "index.html").read_text(encoding="utf-8")
        self.assertEqual(result["project_count"], 1)
        self.assertIn("A test headline", page)
        self.assertIn("Test User", page)
        self.assertIn("Sample", page)
        self.assertIn("No production claim.", page)
        self.assertTrue((output / "project-registry.json").is_file())
        self.assertTrue((output / "project-relationships.json").is_file())


    def test_profile_includes_searchable_project_index_and_relationships(self):
        output = self.root / "searchable-site"
        build(self.config, None, output, self.registry, self.relationships)
        page = (output / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="project-search"', page)
        self.assertIn("data-project-card", page)
        self.assertIn("project-search-status", page)
        self.assertIn('id="relationships"', page)
        self.assertIn("documented research and navigation relationships", page)

    def test_registry_rejects_private_project(self):
        self.write_registry(visibility="private")
        with self.assertRaises(Exception):
            load_project_registry(self.registry, self.relationships)

    def test_registry_rejects_unknown_relationship_endpoint(self):
        self.write_relationships(target="missing-project")
        with self.assertRaises(ValueError):
            load_project_registry(self.registry, self.relationships)

    def test_registry_rejects_duplicate_relationship(self):
        self.write_relationships(target=None)
        graph = json.loads(self.relationships.read_text(encoding="utf-8"))
        edge = {"from": "sample", "to": "sample", "type": "complements", "reason": "Self link"}
        graph["relationships"] = [edge, edge]
        self.relationships.write_text(json.dumps(graph), encoding="utf-8")
        with self.assertRaises(Exception):
            load_project_registry(self.registry, self.relationships)

    def test_rejects_invalid_external_urls(self):
        data = json.loads(self.config.read_text())
        data["links"][0]["url"] = "javascript:alert(1)"
        self.config.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            load_config(self.config)

    def test_html_is_escaped(self):
        data = json.loads(self.config.read_text())
        data["headline"] = "<script>alert(1)</script>"
        self.config.write_text(json.dumps(data))
        build(self.config, None, self.root / "escaped", self.registry, self.relationships)
        page = (self.root / "escaped" / "index.html").read_text()
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertIn("&lt;script&gt;", page)


if __name__ == "__main__":
    unittest.main()

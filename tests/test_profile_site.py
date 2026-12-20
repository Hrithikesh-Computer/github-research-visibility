import json
import tempfile
import unittest
from pathlib import Path

from scripts.build_profile_site import build, load_config, load_project_registry

class ProfileSiteTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.config=self.root/"profile.json"
        self.config.write_text(json.dumps({
            "schema_version":1,"name":"Test User","eyebrow":"Research","headline":"A test headline",
            "intro":"A short introduction.","focus":[{"title":"Systems","description":"Reliability."}],
            "projects":[{"name":"project","category":"Research","description":"A project.",
                        "url":"https://github.com/example/project","evidence":"https://github.com/example/project/blob/main/EVIDENCE.md"}],
            "method":[{"title":"Verify","description":"Check the evidence."}],
            "links":[{"label":"GitHub","url":"https://github.com/example"}],
            "disclaimers":["No production claim."]
        }),encoding="utf-8")
    def tearDown(self):
        self.tmp.cleanup()
    def test_builds_profile_homepage_and_project_links(self):
        output=self.root/"site"
        result=build(self.config,None,output)
        page=(output/"index.html").read_text(encoding="utf-8")
        self.assertEqual(result["project_count"],1)
        self.assertIn("A test headline",page)
        self.assertIn("Test User",page)
        self.assertIn("https://github.com/example",page)
        self.assertIn("https://github.com/example/project",page)
        self.assertIn("No production claim.",page)

    def test_public_registry_drives_project_cards_and_exports(self):
        registry = self.root / "registry.json"
        relationships = self.root / "relationships.json"
        registry.write_text(json.dumps({
            "schema_version": 1, "registry_id": "test", "owner": "example",
            "visibility_policy": {"public_registry_contains_only_public_repositories": True, "private_source_ingestion_enabled": False},
            "metadata_contract": {"required_fields": ["project_id", "name", "repository", "visibility", "project_kind", "status", "summary", "evidence_url", "limitations"], "project_id_pattern": "lowercase-kebab-case", "repository_format": "owner/name", "allowed_visibility": ["public"], "status_is_not_evidence_level": True, "limitations_required": True},
            "projects": [{"project_id": "sample", "name": "Sample", "repository": "example/sample", "visibility": "public", "project_kind": "research", "status": "active", "summary": "A sample project.", "evidence_url": "https://github.com/example/sample", "limitations": ["No production claim."]}]
        }), encoding="utf-8")
        relationships.write_text(json.dumps({"schema_version": 1, "relationship_types": ["complements"], "relationships": []}), encoding="utf-8")
        output = self.root / "registry-site"
        result = build(self.config, None, output, registry, relationships)
        page = (output / "index.html").read_text(encoding="utf-8")
        self.assertEqual(result["project_count"], 1)
        self.assertIn("Sample", page)
        self.assertIn("No production claim.", page)
        self.assertTrue((output / "project-registry.json").is_file())
        self.assertTrue((output / "project-relationships.json").is_file())

    def test_registry_rejects_private_project(self):
        registry = self.root / "registry.json"
        registry.write_text(json.dumps({
            "schema_version": 1, "registry_id": "test", "owner": "example",
            "visibility_policy": {"public_registry_contains_only_public_repositories": True, "private_source_ingestion_enabled": False},
            "metadata_contract": {"required_fields": ["project_id", "name", "repository", "visibility", "project_kind", "status", "summary", "evidence_url", "limitations"], "project_id_pattern": "lowercase-kebab-case", "repository_format": "owner/name", "allowed_visibility": ["public"], "status_is_not_evidence_level": True, "limitations_required": True},
            "projects": [{"project_id": "private-sample", "name": "Private", "repository": "example/private", "visibility": "private", "project_kind": "research", "status": "active", "summary": "Must not be public.", "evidence_url": "https://github.com/example/private", "limitations": ["Private."]}]
        }), encoding="utf-8")
        with self.assertRaises(ValueError):
            load_project_registry(registry)

    def test_rejects_invalid_external_urls(self):
        data=json.loads(self.config.read_text())
        data["projects"][0]["url"]="javascript:alert(1)"
        self.config.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            load_config(self.config)
    def test_html_is_escaped(self):
        data=json.loads(self.config.read_text())
        data["headline"]="<script>alert(1)</script>"
        self.config.write_text(json.dumps(data))
        build(self.config,None,self.root/"escaped")
        page=(self.root/"escaped"/"index.html").read_text()
        self.assertNotIn("<script>",page)
        self.assertIn("&lt;script&gt;",page)

if __name__=="__main__":
    unittest.main()

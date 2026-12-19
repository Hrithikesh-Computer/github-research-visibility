import json
import tempfile
import unittest
from pathlib import Path

from scripts.build_profile_site import build, load_config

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

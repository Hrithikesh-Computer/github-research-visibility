import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class MediaProviderConfigTests(unittest.TestCase):
    def test_media_provider_is_hosted_and_approval_gated(self):
        config = json.loads((ROOT / "config" / "media.json").read_text(encoding="utf-8"))
        self.assertEqual(config["provider"], "tts_ai")
        self.assertTrue(config["model"])
        self.assertEqual(config["voice"], "auto")
        self.assertEqual(config["model"], "piper")
        self.assertEqual(config["max_narration_characters"], 450)
        self.assertEqual(config["max_slides"], 6)
        self.assertLessEqual(config["max_assets_per_run"], 1)
        policy = config["publishing"]
        self.assertIs(policy["direct_publish"], False)
        self.assertIs(policy["social_scheduling"], False)
        self.assertIs(policy["media_review_required"], True)

    def test_windows_runner_fonts_are_configured(self):
        config = json.loads((ROOT / "config" / "media.json").read_text(encoding="utf-8"))
        self.assertIn("C:/Windows/Fonts/", config["video"]["font_file"])
        self.assertIn("C:/Windows/Fonts/", config["video"]["font_bold_file"])

if __name__ == "__main__":
    unittest.main()

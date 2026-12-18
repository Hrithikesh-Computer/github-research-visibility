import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).parents[1]
SPEC = importlib.util.spec_from_file_location("ai_media", ROOT / "scripts" / "generate_ai_media.py")
MEDIA = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MEDIA)


class AIMediaTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "schema_version": 1, "model": "gpt-realtime-2.1-mini", "voice": "marin",
            "max_assets_per_run": 1, "max_narration_characters": 8000, "max_slides": 5,
            "voice_instructions": "Read verbatim.",
            "voice_disclosure": "This narration uses an AI-generated voice.",
            "video": {"width": 1920, "height": 1080, "fps": 30,
                      "font_file": "/font.ttf", "font_bold_file": "/font-bold.ttf",
                      "background": "0x101827", "panel": "0x1D2A3C", "accent": "0x5EEAD4"},
            "selection": {"content_types": ["technical_note", "dev_article"]},
            "publishing": {"direct_publish": False, "social_scheduling": False,
                           "media_review_required": True}
        }
        self.body = (
            "# Engineering note\n\n## What the source records\n\n"
            "GitHub recorded a change to the repository state contract. "
            "The source shows a new explicit state transition. "
            "The available evidence does not establish motivation or production impact.\n\n"
            "## Validation status\n\nTests executed: unknown. Tests passed: unknown.\n\n"
            "## Evidence references\n\n- https://github.com/octocat/agents/commit/abcdef1234567\n"
        )
        self.asset = {
            "schema_version": 1, "asset_id": "asset-1", "content_type": "technical_note",
            "title": "Engineering note", "body_file": "assets/asset-1.md",
            "body_sha256": MEDIA.digest(self.body.encode()), "asset_revision": "a" * 64,
            "source_change_ids": ["change-1"], "claim_ids": ["claim-1"], "evidence_ids": ["ev-1"],
            "status": "draft_requires_review", "generated_at": "2026-12-18T10:00:00Z",
            "generator_version": "evidence_content_v1"
        }
        self.approval = {
            "schema_version": 1, "id": "approval-1", "asset_id": "asset-1",
            "asset_revision": "a" * 64, "platform": "technical_note", "evidence_ids": ["ev-1"],
            "state": "approved", "reviewer": "author",
            "created_at": "2026-12-18T10:00:00Z", "updated_at": "2026-12-18T10:00:00Z",
            "decision_notes": "Approved"
        }

    def setup_state(self, root, approval=None, asset=None):
        state = root / "state"
        content = state / "content"
        (content / "assets").mkdir(parents=True)
        (root / "media.json").write_text(json.dumps(self.config), encoding="utf-8")
        (content / self.asset["body_file"]).write_text(self.body, encoding="utf-8")
        (content / "content_assets.jsonl").write_text(json.dumps(asset or self.asset) + "\n", encoding="utf-8")
        record = self.approval if approval is None else approval
        (content / "content_approvals.jsonl").write_text(json.dumps(record) + "\n", encoding="utf-8")
        return root / "media.json", state, root / "out"

    async def fake_audio(self, text, api_key, model, voice, instructions):
        return b"\x00\x00" * 24000

    def fake_mp3(self, wav, destination):
        Path(destination).write_bytes(b"fake-mp3")

    def fake_video(self, board, wav, destination, config, temp):
        Path(destination).write_bytes(b"fake-mp4")

    def test_narration_discloses_ai_voice_and_omits_reference_section(self):
        text = MEDIA.narration_text(self.body, self.config["voice_disclosure"], 8000)
        self.assertTrue(text.startswith("This narration uses an AI-generated voice."))
        self.assertNotIn("https://github.com", text)
        self.assertIn("Tests passed: unknown", text)

    def test_narration_preserves_markdown_link_text_bold_and_inline_code(self):
        markdown = (
            "# Briefing\\n\\n"
            "A [source label](https://example.com/change) supports **important detail** "
            "and `explicit_state` remains readable.\\n\\n"
            "This sentence is long enough to pass the narration minimum length check. "
            "Another sentence confirms that the parser preserves the original words.\\n"
        )
        text = MEDIA.narration_text(markdown, "AI voice disclosure.", 8000)
        self.assertIn("source label", text)
        self.assertIn("important detail", text)
        self.assertIn("explicit_state", text)
        self.assertNotIn("\\\\1", text)
        self.assertNotIn("https://example.com", text)

    def test_storyboard_preserves_sentence_order(self):
        board = MEDIA.make_storyboard("Title", "First sentence. Second sentence. Third sentence. Fourth sentence.", 3)
        self.assertEqual(" ".join(x["narration"] for x in board["slides"]),
                         "First sentence. Second sentence. Third sentence. Fourth sentence.")
        self.assertLessEqual(len(board["slides"]), 3)

    def test_unapproved_content_is_not_selected(self):
        with tempfile.TemporaryDirectory() as temp:
            _, state, _ = self.setup_state(Path(temp), approval=dict(self.approval, state="draft"))
            self.assertEqual(MEDIA.select_approved(state, self.config), [])

    def test_revision_and_evidence_must_match(self):
        with tempfile.TemporaryDirectory() as temp:
            _, state, _ = self.setup_state(Path(temp), approval=dict(self.approval, asset_revision="b" * 64))
            self.assertEqual(MEDIA.select_approved(state, self.config), [])
        with tempfile.TemporaryDirectory() as temp:
            _, state, _ = self.setup_state(Path(temp), approval=dict(self.approval, evidence_ids=["other"]))
            self.assertEqual(MEDIA.select_approved(state, self.config), [])

    def test_missing_key_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            config, state, output = self.setup_state(Path(temp))
            # Exercise the legacy OpenAI adapter explicitly; the default hosted
            # TTS.ai provider intentionally does not require OPENAI_API_KEY.
            value = json.loads(config.read_text(encoding="utf-8"))
            value["provider"] = "openai_realtime"
            config.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "OPENAI_API_KEY"):
                MEDIA.build(config, state, output, "")

    def test_body_hash_mismatch_fails_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config, state, output = self.setup_state(root)
            bad = dict(self.asset, body_sha256="0" * 64)
            (state / "content" / "content_assets.jsonl").write_text(json.dumps(bad) + "\n")
            with self.assertRaisesRegex(ValueError, "hash does not match"):
                MEDIA.build(config, state, output, "test-key")

    def test_full_build_creates_media_manifest_and_separate_approval(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config, state, output = self.setup_state(root)
            records, summary = MEDIA.build(
                config, state, output, "test-key", generated_at="2026-12-18T12:00:00Z",
                audio_fn=self.fake_audio, video_fn=self.fake_video, mp3_fn=self.fake_mp3
            )
            manifest = [json.loads(x) for x in (state / "media" / "media_manifest.jsonl").read_text().splitlines()]
            approvals = [json.loads(x) for x in (state / "media" / "media_approvals.jsonl").read_text().splitlines()]
        self.assertEqual(len(records), 1)
        self.assertEqual(manifest[0]["review_state"], "draft_requires_review")
        self.assertEqual(approvals[0]["state"], "draft")
        self.assertFalse(summary["direct_publish"])
        self.assertEqual(manifest[0]["voice_disclosure"], "AI-generated voice")

    def test_publish_config_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            config, state, output = self.setup_state(root)
            value = json.loads(config.read_text())
            value["publishing"]["direct_publish"] = True
            config.write_text(json.dumps(value), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "forbidden"):
                MEDIA.build(config, state, output, "test-key")


if __name__ == "__main__":
    unittest.main()

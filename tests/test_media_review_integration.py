import json, tempfile, unittest
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from audit_media_review import audit_media
from persist_media_files import sync_media_files

class MediaReviewIntegrationTests(unittest.TestCase):
    def write(self,path,rows):
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text("".join(json.dumps(x)+"\n" for x in rows),encoding="utf-8")

    def test_approved_media_becomes_effectively_stale_when_content_revision_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.write(root/"content/content_assets.jsonl",[{"asset_id":"a","asset_revision":"new","evidence_ids":["e1"]}])
            self.write(root/"media/media_manifest.jsonl",[{"media_id":"m","source_content_asset_id":"a","source_content_revision":"old","evidence_ids":["e1"]}])
            self.write(root/"media/media_approvals.jsonl",[{"media_id":"m","state":"approved"}])
            result=audit_media(root)[0]
            self.assertEqual(result["effective_review_state"],"stale")
            self.assertIn("source_content_revision_changed",result["stale_reasons"])

    def test_media_blocked_when_source_evidence_set_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.write(root/"content/content_assets.jsonl",[{"asset_id":"a","asset_revision":"same","evidence_ids":["e2"]}])
            self.write(root/"media/media_manifest.jsonl",[{"media_id":"m","source_content_asset_id":"a","source_content_revision":"same","evidence_ids":["e1"]}])
            self.write(root/"media/media_approvals.jsonl",[{"media_id":"m","state":"in_review"}])
            self.assertEqual(audit_media(root)[0]["effective_review_state"],"blocked")

    def test_media_files_are_copied_and_manifest_paths_rebound(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); generated=root/"generated"; (generated/"media-id").mkdir(parents=True)
            (generated/"media-id/audio.mp3").write_bytes(b"audio")
            (generated/"media-id/video.mp4").write_bytes(b"video")
            self.write(root/"state/media/media_manifest.jsonl",[{"media_id":"media-id","files":{"audio_mp3":"media-id/audio.mp3","video_mp4":"media-id/video.mp4"}}])
            result=sync_media_files(root/"state",generated)
            row=json.loads((root/"state/media/media_manifest.jsonl").read_text().splitlines()[0])
            self.assertEqual(result["files_persisted"],2)
            self.assertEqual((root/"state/media"/row["files"]["audio_mp3"]).read_bytes(),b"audio")
            self.assertEqual((root/"state/media"/row["files"]["video_mp4"]).read_bytes(),b"video")

if __name__=="__main__": unittest.main()

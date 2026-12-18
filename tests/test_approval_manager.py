import importlib.util,json,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).parents[1]; SPEC=importlib.util.spec_from_file_location("approval_manager",ROOT/"scripts"/"manage_approvals.py"); APP=importlib.util.module_from_spec(SPEC); SPEC.loader.exec_module(APP)
class ApprovalTests(unittest.TestCase):
 def setup(self,root):
  state=root/"state"; c=state/"content"; m=state/"media"; c.mkdir(parents=True); m.mkdir(); rev="a"*64; ev=["ev-1","ev-2"]
  (c/"content_assets.jsonl").write_text(json.dumps({"asset_id":"asset-1","asset_revision":rev,"evidence_ids":ev,"content_type":"technical_note","generated_at":"2026-12-18T10:00:00Z"})+"\n")
  (m/"media_manifest.jsonl").write_text(json.dumps({"media_id":"media-1","source_content_asset_id":"asset-1","source_content_revision":rev,"evidence_ids":ev,"generated_at":"2026-12-18T10:00:00Z"})+"\n")
  return state,rev,ev
 def test_content_requires_review_before_approval(self):
  with tempfile.TemporaryDirectory() as t:
   state,rev,_=self.setup(Path(t))
   with self.assertRaisesRegex(ValueError,"Invalid approval transition"): APP.apply_transition(state,"content","asset-1",rev,"approve","reviewer")
   APP.apply_transition(state,"content","asset-1",rev,"start_review","reviewer")
   result=APP.apply_transition(state,"content","asset-1",rev,"approve","reviewer","Checked")
  self.assertEqual(result["state"],"approved")
 def test_media_has_separate_approval(self):
  with tempfile.TemporaryDirectory() as t:
   state,rev,_=self.setup(Path(t)); APP.apply_transition(state,"media","media-1",rev,"start_review","reviewer"); result=APP.apply_transition(state,"media","media-1",rev,"approve","reviewer")
   rows=[json.loads(x) for x in (state/"media"/"media_approvals.jsonl").read_text().splitlines()]
  self.assertEqual(result["state"],"approved"); self.assertEqual(rows[0]["state"],"approved")
 def test_stale_revision_rejected(self):
  with tempfile.TemporaryDirectory() as t:
   state,rev,_=self.setup(Path(t))
   with self.assertRaisesRegex(ValueError,"Stale revision"): APP.apply_transition(state,"content","asset-1","b"*64,"start_review","reviewer")
 def test_evidence_mismatch_rejected(self):
  with tempfile.TemporaryDirectory() as t:
   state,rev,_=self.setup(Path(t)); path=state/"content"/"content_approvals.jsonl"
   row={"schema_version":1,"id":"ap","asset_id":"asset-1","asset_revision":rev,"evidence_ids":["other"],"state":"draft","created_at":"2026-12-18T10:00:00Z","updated_at":"2026-12-18T10:00:00Z"}
   path.write_text(json.dumps(row)+"\n")
   with self.assertRaisesRegex(ValueError,"evidence set"): APP.apply_transition(state,"content","asset-1",rev,"start_review","reviewer")
 def test_audit_records_actor_revision_and_transition(self):
  with tempfile.TemporaryDirectory() as t:
   state,rev,ev=self.setup(Path(t)); APP.apply_transition(state,"content","asset-1",rev,"start_review","octocat","Review","2026-12-18T12:00:00Z")
   events=[json.loads(x) for x in (state/"content"/"approval_events.jsonl").read_text().splitlines()]
  self.assertEqual(events[0]["reviewer"],"octocat"); self.assertEqual(events[0]["asset_revision"],rev); self.assertEqual(events[0]["evidence_ids"],ev)
 def test_empty_actor_rejected(self):
  with tempfile.TemporaryDirectory() as t:
   state,rev,_=self.setup(Path(t))
   with self.assertRaisesRegex(ValueError,"reviewer identity"): APP.apply_transition(state,"content","asset-1",rev,"start_review","")
 def test_reject_then_reopen(self):
  with tempfile.TemporaryDirectory() as t:
   state,rev,_=self.setup(Path(t)); APP.apply_transition(state,"content","asset-1",rev,"start_review","reviewer"); APP.apply_transition(state,"content","asset-1",rev,"reject","reviewer"); result=APP.apply_transition(state,"content","asset-1",rev,"start_review","reviewer")
  self.assertEqual(result["state"],"in_review")
 def test_revoked_cannot_be_reapproved(self):
  with tempfile.TemporaryDirectory() as t:
   state,rev,_=self.setup(Path(t)); APP.apply_transition(state,"content","asset-1",rev,"start_review","reviewer"); APP.apply_transition(state,"content","asset-1",rev,"approve","reviewer"); APP.apply_transition(state,"content","asset-1",rev,"revoke","reviewer")
   with self.assertRaisesRegex(ValueError,"Invalid approval transition"): APP.apply_transition(state,"content","asset-1",rev,"approve","reviewer")
if __name__=="__main__": unittest.main()

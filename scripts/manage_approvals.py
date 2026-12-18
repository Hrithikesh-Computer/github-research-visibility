#!/usr/bin/env python3
"""Apply a human approval transition to an exact content or media revision."""
import argparse, datetime as dt, hashlib, json, os, tempfile
from pathlib import Path
from jsonschema import Draft202012Validator, FormatChecker
SCHEMA_DIR=Path(__file__).resolve().parents[1]/"schemas"
ALLOWED={"draft":{"in_review"},"in_review":{"approved","rejected","revoked"},"rejected":{"in_review"},"approved":{"revoked"},"revoked":set(),"stale":{"in_review"}}
def read_jsonl(path):
 path=Path(path)
 if not path.exists(): return []
 rows=[]
 for n,line in enumerate(path.read_text(encoding="utf-8").splitlines(),1):
  if line.strip():
   try: rows.append(json.loads(line))
   except json.JSONDecodeError as exc: raise RuntimeError(f"Malformed JSONL {path}:{n}") from exc
 return rows
def atomic_write(path,data):
 path=Path(path); path.parent.mkdir(parents=True,exist_ok=True); fd,tmp=tempfile.mkstemp(prefix=path.name+".",dir=str(path.parent))
 try:
  with os.fdopen(fd,"wb") as stream: stream.write(data); stream.flush(); os.fsync(stream.fileno())
  os.replace(tmp,path)
 finally:
  if os.path.exists(tmp): os.unlink(tmp)
def write_jsonl(path,rows): atomic_write(path,b"".join(json.dumps(x,sort_keys=True).encode()+b"\n" for x in rows))
def stable_id(*parts): return hashlib.sha256("|".join(map(str,parts)).encode()).hexdigest()
def now_utc(): return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00","Z")
def validate(row,name):
 schema=json.loads((SCHEMA_DIR/name).read_text(encoding="utf-8")); Draft202012Validator.check_schema(schema)
 errors=list(Draft202012Validator(schema,format_checker=FormatChecker()).iter_errors(row))
 if errors: raise ValueError(f"{name}: {errors[0].message}")
def load_target(state,kind,asset_id):
 root=Path(state)
 if kind=="content":
  base=root/"content"; manifest=read_jsonl(base/"content_assets.jsonl"); apath=base/"content_approvals.jsonl"; key="asset_id"; revkey="asset_revision"; schema="approval_record.schema.json"
 elif kind=="media":
  base=root/"media"; manifest=read_jsonl(base/"media_manifest.jsonl"); apath=base/"media_approvals.jsonl"; key="media_id"; revkey="source_content_revision"; schema="media_approval.schema.json"
 else: raise ValueError("kind must be content or media")
 found=[x for x in manifest if x.get(key)==asset_id]
 if len(found)!=1: raise ValueError(f"Expected one manifest record; found {len(found)}")
 target=found[0]; revision=target.get(revkey); evidence=sorted(target.get("evidence_ids",[])); approvals=read_jsonl(apath)
 found=[x for x in approvals if x.get(key)==asset_id and x.get(revkey)==revision]
 if len(found)>1: raise ValueError("Duplicate approval projection for revision")
 if found: current=found[0]
 else:
  timestamp=target.get("generated_at") or now_utc()
  current={"schema_version":1,"id":"approval-"+stable_id(kind,asset_id,revision)[:32],key:asset_id,revkey:revision,"evidence_ids":evidence,"state":"draft","created_at":timestamp,"updated_at":timestamp,"decision_notes":"No human decision recorded."}
  if kind=="content": current["platform"]=target.get("content_type","")
  else: current["source_content_asset_id"]=target.get("source_content_asset_id","")
 if sorted(current.get("evidence_ids",[]))!=evidence: raise ValueError("Approval evidence set does not match current manifest")
 return {"base":base,"revision":revision,"evidence":evidence,"approval":current,"approvals":approvals,"path":apath,"schema":schema,"key":key}
def apply_transition(state,kind,asset_id,expected_revision,action,actor,notes="",timestamp=None):
 if not actor or not actor.strip(): raise ValueError("A non-empty reviewer identity is required")
 actions={"start_review":"in_review","approve":"approved","reject":"rejected","revoke":"revoked"}
 if action not in actions: raise ValueError("Unsupported action")
 item=load_target(state,kind,asset_id)
 if not expected_revision or expected_revision!=item["revision"]: raise ValueError("Stale revision: supplied revision does not match current manifest")
 current=item["approval"]; old=current["state"]; new=actions[action]
 if new not in ALLOWED.get(old,set()): raise ValueError(f"Invalid approval transition: {old} -> {new}")
 timestamp=timestamp or now_utc(); updated=dict(current)
 updated.update({"state":new,"reviewer":actor.strip(),"updated_at":timestamp,"decision_notes":notes.strip()})
 validate(updated,item["schema"])
 event_id=stable_id(kind,asset_id,item["revision"],old,new,actor.strip(),timestamp)
 events_path=item["base"]/"approval_events.jsonl"; events=read_jsonl(events_path)
 if any(x.get("event_id")==event_id for x in events): raise ValueError("Duplicate approval event")
 event={"schema_version":1,"event_id":event_id,"asset_kind":kind,"asset_id":asset_id,"asset_revision":item["revision"],"evidence_ids":item["evidence"],"from_state":old,"to_state":new,"action":action,"reviewer":actor.strip(),"occurred_at":timestamp,"notes":notes.strip()}
 schema=json.loads((SCHEMA_DIR/"approval_event.schema.json").read_text(encoding="utf-8"))
 Draft202012Validator(schema,format_checker=FormatChecker()).validate(event)
 approvals=[updated if x.get("id")==current.get("id") else x for x in item["approvals"]]
 if not any(x.get("id")==current.get("id") for x in item["approvals"]): approvals.append(updated)
 write_jsonl(item["path"],approvals); write_jsonl(events_path,events+[event])
 return {"asset_id":asset_id,"kind":kind,"revision":item["revision"],"from_state":old,"state":new,"reviewer":actor.strip(),"event_id":event_id}
def main():
 p=argparse.ArgumentParser(description=__doc__); p.add_argument("--state-dir",default="data/ingestion"); p.add_argument("--kind",choices=["content","media"],required=True); p.add_argument("--asset-id",required=True); p.add_argument("--revision",required=True); p.add_argument("--action",choices=["start_review","approve","reject","revoke"],required=True); p.add_argument("--actor",default=os.environ.get("GITHUB_ACTOR","")); p.add_argument("--notes",default=""); a=p.parse_args()
 print(json.dumps(apply_transition(a.state_dir,a.kind,a.asset_id,a.revision,a.action,a.actor,a.notes),indent=2,sort_keys=True))
if __name__=="__main__": main()

#!/usr/bin/env python3
"""Build a read-only static dashboard from configured public engineering records."""
import argparse, datetime as dt, hashlib, json, shutil
from pathlib import Path
from urllib.parse import urlparse
ROOT=Path(__file__).resolve().parent
def readj(p,default=None):
 p=Path(p); return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default
def readl(p):
 p=Path(p)
 if not p.exists(): return []
 out=[]
 for n,line in enumerate(p.read_text(encoding="utf-8").splitlines(),1):
  if line.strip():
   try: x=json.loads(line)
   except json.JSONDecodeError as e: raise RuntimeError(f"Malformed JSONL {p}:{n}") from e
   if not isinstance(x,dict): raise RuntimeError(f"Expected object {p}:{n}")
   out.append(x)
 return out
def read_jsonl(path):
 return readl(path)
def validurl(x):
 u=urlparse(str(x or "")); return u.scheme in ("http","https") and bool(u.netloc)
def build(registry,state,out,repo="Hrithikesh-Computer/github-research-visibility"):
 cfg=readj(registry)
 if cfg.get("schema_version")!=1: raise RuntimeError("Unsupported repository registry")
 state=Path(state); out=Path(out)
 public={x["full_name"]:x for x in cfg.get("repositories",[]) if x.get("enabled",True) and x.get("visibility","public")=="public" and x.get("full_name")}
 projects=[x for x in readl(state/"knowledge_projects.jsonl") if x.get("repository") in public]
 pbyrepo={x["repository"]:x for x in projects}; pbyid={x["project_id"]:x for x in projects}
 changes=[x for x in readl(state/"engineering_changes.jsonl") if x.get("repository",{}).get("visibility")=="public" and x.get("repository",{}).get("full_name") in public]
 changes.sort(key=lambda x:x.get("observed_at",""),reverse=True); cids={x.get("id") for x in changes}
 events=[x for x in readl(state/"events.jsonl") if x.get("repository") in public and validurl(x.get("source_url"))]
 events.sort(key=lambda x:x.get("observed_at",""),reverse=True)
 milestones=[x for x in readl(state/"milestones.jsonl") if x.get("repository") in public]
 eids={e for x in changes+milestones for e in x.get("evidence_ids",[])}
 for x in events: eids.add("evidence-"+hashlib.sha256((str(x.get("event_id",""))+"|event").encode()).hexdigest()[:32])
 evidence=[x for x in readl(state/"evidence.jsonl") if x.get("id") in eids and validurl(x.get("source_url"))]
 eids={x.get("id") for x in evidence}
 topics=readl(state/"knowledge_topics.jsonl"); links=[x for x in readl(state/"knowledge_links.jsonl") if set(x.get("evidence_ids",[])).issubset(eids)]
 decisions=[x for x in readl(state/"decision_candidates.jsonl") if x.get("project_id") in pbyid and set(x.get("evidence_ids",[])).issubset(eids)]
 patterns=[x for x in readl(state/"pattern_candidates.jsonl") if set(x.get("repositories",[])).issubset(set(public))]
 questions=[x for x in readl(state/"open_questions.jsonl") if x.get("project_id") in pbyid and set(x.get("evidence_ids",[])).issubset(eids)]
 portfolio=readj(state/"portfolio"/"portfolio_snapshot.json",{}) or {}
 portfolio["projects"]=[x for x in portfolio.get("projects",[]) if x.get("repository") in public]
 portfolio["milestones"]=[x for x in portfolio.get("milestones",[]) if set(x.get("evidence_ids",[])).issubset(eids)]
 portfolio["research_topics"]=[x for x in portfolio.get("research_topics",[]) if set(x.get("related_project_ids",[])).intersection(pbyid)]
 cdir=state/"content"; raw=readl(cdir/"content_assets.jsonl"); assets=[]
 for a in raw:
  if not a.get("source_change_ids") or not set(a["source_change_ids"]).issubset(cids): continue
  rel=a.get("body_file","")
  if not rel.startswith("assets/"): continue
  f=cdir/rel
  if not f.is_file(): continue
  body=f.read_text(encoding="utf-8")
  if hashlib.sha256(body.encode()).hexdigest()!=a.get("body_sha256"): continue
  if not set(a.get("evidence_ids",[])).issubset(eids): continue
  a=dict(a); a["body_markdown"]=body[:120000]; assets.append(a)
 aids={x["asset_id"] for x in assets}
 claims=[x for x in readl(cdir/"content_claims.jsonl") if x.get("asset_id") in aids and set(x.get("evidence_ids",[])).issubset(eids)]
 capprovals=[x for x in readl(cdir/"content_approvals.jsonl") if x.get("asset_id") in aids]
 mdir=state/"media"; media=[x for x in readl(mdir/"media_manifest.jsonl") if x.get("source_content_asset_id") in aids and set(x.get("evidence_ids",[])).issubset(eids)]
 mids={x.get("media_id") for x in media}; mapprovals=[x for x in readl(mdir/"media_approvals.jsonl") if x.get("media_id") in mids]
 aevents=[]
 for folder,allowed in ((cdir,aids),(mdir,mids)):
  aevents += [x for x in readl(folder/"approval_events.jsonl") if x.get("asset_id") in allowed]
 for a in assets:
  d=next((x for x in capprovals if x.get("asset_id")==a["asset_id"] and x.get("asset_revision")==a.get("asset_revision")),{})
  a["approval_state"]=d.get("state","draft"); a["approval_reviewer"]=d.get("reviewer")
 content_by_id={x.get("asset_id"):x for x in assets}
 for a in media:
  d=next((x for x in mapprovals if x.get("media_id")==a.get("media_id")),{})
  current=content_by_id.get(a.get("source_content_asset_id")); reasons=[]
  if current is None: reasons.append("source_content_missing")
  else:
   if current.get("asset_revision")!=a.get("source_content_revision"): reasons.append("source_content_revision_changed")
   if sorted(current.get("evidence_ids",[]))!=sorted(a.get("evidence_ids",[])): reasons.append("source_evidence_set_changed")
  raw_state=d.get("state","draft")
  a["approval_state"]=raw_state; a["approval_reviewer"]=d.get("reviewer")
  a["stale_reasons"]=reasons
  a["effective_review_state"]="stale" if reasons and raw_state=="approved" else ("blocked" if reasons else raw_state)
  safe_files={}
  for field,rel in a.get("files",{}).items():
   parts=Path(str(rel)).parts
   if len(parts)!=3 or parts[0]!="files" or parts[1]!=a.get("media_id") or any(x in ("..",".") for x in parts): continue
   source=mdir.joinpath(*parts)
   if not source.is_file() or source.is_symlink(): continue
   target=out/"media"/a["media_id"]/source.name
   target.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(source,target)
   safe_files[field]="media/"+a["media_id"]+"/"+source.name
  a["dashboard_files"]=safe_files
 ps=[]
 for r,c in public.items():
  p=pbyrepo.get(r,{}); pid=p.get("project_id")
  cs=[x for x in changes if x["repository"]["full_name"]==r]; ms=[x for x in milestones if x.get("repository")==r]
  tids={x.get("target_id") for x in links if x.get("relation")=="associated_with" and x.get("source_id")==pid}
  ps.append({"project_id":pid or r,"name":p.get("name") or r.split("/")[-1],"repository":r,"description":p.get("description") or c.get("purpose",""),"change_count":len(cs),"milestone_count":len(ms),"evidence_count":len({e for x in cs for e in x.get("evidence_ids",[])}),"latest_change_at":max([x.get("observed_at","") for x in cs],default=None),"research_topics":[x.get("name") for x in topics if x.get("topic_id") in tids],"source_url":"https://github.com/"+r})
 categories={}
 for x in changes: categories[x.get("category","other")]=categories.get(x.get("category","other"),0)+1
 integrity_report=readj(state/"operations"/"integrity_report.json",{}) or {}
 if integrity_report and not isinstance(integrity_report,dict): raise RuntimeError("Invalid ingestion integrity report")
 if integrity_report.get("status") not in (None,"healthy","warning","failed"): raise RuntimeError("Invalid ingestion integrity status")
 integrity_report={k:v for k,v in integrity_report.items() if k in {"schema_version","generated_at","status","summary","backup","findings"}}
 safe_integrity_codes = {
  "invalid_event_id", "duplicate_event_ids", "event_outside_public_allowlist",
  "checkpoint_outside_public_allowlist", "invalid_repository_checkpoint",
  "invalid_evidence_reference_list", "missing_evidence_references",
  "invalid_last_run_status", "stale_ingestion_run", "invalid_last_run_timestamp",
  "missing_ingestion_run_report", "backup_verification_failed",
 }
 integrity_report["findings"]=[
  {k:v for k,v in x.items() if k in {"severity","code","count","examples","age_hours","repository"}}
  for x in integrity_report.get("findings",[])
  if x.get("severity") in ("error","warning") and x.get("code") in safe_integrity_codes
 ]
 ingestion_report=readj(state/"operations"/"last_ingestion_run.json",{}) or {}
 if ingestion_report and not isinstance(ingestion_report,dict): raise RuntimeError("Invalid ingestion run report")
 if ingestion_report.get("status") not in (None,"success","failed"): raise RuntimeError("Invalid ingestion run status")
 ingestion_report={k:v for k,v in ingestion_report.items() if k in {"schema_version","run_id","status","started_at","finished_at","repositories_scanned","new_events","checkpoint_committed","event_log_committed","repositories"}}
 ingestion_report["repositories"]=[{"repository":x.get("repository"),"status":x.get("status"),"events_observed":x.get("events_observed",0),"new_events":x.get("new_events",0),"commit_scan_truncated":bool(x.get("commit_scan_truncated")),"activity_scan_truncated":x.get("activity_scan_truncated",{})} for x in ingestion_report.get("repositories",[]) if x.get("repository") in public]
 ingestion_report["repositories"]=ingestion_report.get("repositories",[])
 run_history=[]
 history_path=state/"operations"/"ingestion_runs.jsonl"
 for row in readl(history_path):
  if not isinstance(row,dict) or row.get("status") not in ("success","failed"): continue
  safe_rows=[]
  for item in row.get("repositories",[]):
   if not isinstance(item,dict) or item.get("repository") not in public: continue
   safe_rows.append({"repository":item.get("repository"),"status":item.get("status"),"events_observed":item.get("events_observed",0),"new_events":item.get("new_events",0),"commit_scan_truncated":bool(item.get("commit_scan_truncated")),"activity_scan_truncated":{k:bool(v) for k,v in (item.get("activity_scan_truncated") or {}).items() if k in ("issues","pull_requests","releases")},"error_type":item.get("error_type")})
  # Do not expose runs that contain no configured public repositories.
  if not safe_rows: continue
  run_history.append({"run_id":row.get("run_id"),"status":row.get("status"),"started_at":row.get("started_at"),"finished_at":row.get("finished_at"),"repositories_scanned":len(safe_rows),"new_events":sum(x.get("new_events",0) for x in safe_rows),"checkpoint_committed":bool(row.get("checkpoint_committed")),"event_log_committed":bool(row.get("event_log_committed")),"repositories":safe_rows})
 run_history.sort(key=lambda x:x.get("finished_at") or x.get("started_at") or "",reverse=True)
 ingestion_report["history"]=run_history[:100]
 operational_timeline=[]
 for row in ingestion_report.get("history",[]):
  operational_timeline.append({"type":"ingestion","occurred_at":row.get("finished_at") or row.get("started_at"),"status":row.get("status"),"title":"Repository ingestion run","summary":str(row.get("repositories_scanned",0))+" repositories · "+str(row.get("new_events",0))+" new events","run_id":row.get("run_id")})
 operations_dir=state/"operations"
 integrity_history_dir=operations_dir/"integrity-history"
 integrity_files=sorted(integrity_history_dir.glob("integrity-*.json")) if integrity_history_dir.exists() else []
 if not integrity_files and integrity_report.get("generated_at"):
  # The latest report is also the only retained report on fresh installs.
  integrity_files=[None]
 for report_file in integrity_files[-100:]:
  report_row=(integrity_report if report_file is None else readj(report_file,{})) or {}
  if not isinstance(report_row,dict) or report_row.get("status") not in ("healthy","warning","failed"): continue
  summary=report_row.get("summary") or {}
  operational_timeline.append({"type":"integrity","occurred_at":report_row.get("generated_at"),"status":report_row.get("status"),"title":"Ingestion integrity audit","summary":str(summary.get("errors",0))+" errors · "+str(summary.get("warnings",0))+" warnings","findings":[{"severity":x.get("severity"),"code":x.get("code"),"count":x.get("count",1)} for x in report_row.get("findings",[]) if x.get("code") in safe_integrity_codes and x.get("severity") in ("error","warning")]})
 recovery_report=readj(operations_dir/"recovery_drill.json",{}) or {}
 if isinstance(recovery_report,dict) and recovery_report.get("status") in ("passed","failed"):
  recovery_summary=recovery_report.get("restored_integrity_summary") or {}
  operational_timeline.append({"type":"recovery","occurred_at":recovery_report.get("completed_at"),"status":recovery_report.get("status"),"title":"Backup and restore drill","summary":str(recovery_report.get("restored_file_count",0))+" files restored · hash match "+str(bool(recovery_report.get("file_hashes_match"))),"backup_verified":bool(recovery_report.get("backup_verified")),"integrity_status":recovery_report.get("restored_integrity_status")})
 content_titles={x.get("asset_id"):x.get("title") or x.get("asset_id") for x in assets}
 media_titles={x.get("media_id"):x.get("source_content_asset_id") or x.get("media_id") for x in media}
 for event in aevents:
  kind=event.get("asset_kind")
  asset_id=event.get("asset_id")
  allowed=aids if kind=="content" else mids if kind=="media" else set()
  if asset_id not in allowed: continue
  operational_timeline.append({"type":"approval","occurred_at":event.get("occurred_at"),"status":event.get("to_state"),"title":"Content approval decision" if kind=="content" else "Media approval decision","summary":str(event.get("action","decision"))+" · "+str(event.get("from_state",""))+" → "+str(event.get("to_state","")),"asset_id":asset_id,"asset_title":content_titles.get(asset_id) if kind=="content" else media_titles.get(asset_id),"actor":event.get("reviewer"),"asset_kind":kind})
 operational_timeline.sort(key=lambda x:x.get("occurred_at") or "",reverse=True)
 operational_timeline=operational_timeline[:500]
 operational_summary={kind:sum(1 for row in operational_timeline if row.get("type")==kind) for kind in ("ingestion","integrity","recovery","approval")}
 generated=dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00","Z")
 psummary=readj(state/"portfolio"/"portfolio_summary.json",{}) or {}
 data={"schema_version":1,"generated_at":generated,"platform_repository":repo,"approval_workflow_url":"https://github.com/"+repo+"/actions/workflows/human-approval.yml","visibility_scope":"Enabled public repositories only. Private repositories and unlinked records are excluded.","pipeline":{"repository_count":len(public),"project_count":len(ps),"event_count":len(events),"engineering_change_count":len(changes),"evidence_count":len(evidence),"research_topic_count":len(topics),"milestone_count":len(milestones),"content_asset_count":len(assets),"media_asset_count":len(media),"pending_content_approvals":sum(x["approval_state"] in ("draft","in_review") for x in assets),"pending_media_approvals":sum(x["approval_state"] in ("draft","in_review") for x in media),"category_counts":categories,"latest_source_observation":max([x.get("observed_at","") for x in changes+events],default=None),"external_publish_actions":False},"projects":ps,"changes":changes[:300],"events":events[:300],"evidence":evidence[:1000],"research_topics":topics,"knowledge_links":links,"milestones":milestones[:500],"decision_candidates":decisions,"pattern_candidates":patterns,"open_questions":questions,"portfolio":portfolio,"content_assets":assets[:100],"content_claims":claims,"content_approvals":capprovals,"media_assets":media,"media_approvals":mapprovals,"approval_events":aevents[:500],"source_summaries":[readj(state/"knowledge_summary.json",{}),psummary,readj(cdir/"content_summary.json",{}),readj(mdir/"media_summary.json",{})],"ingestion_health":ingestion_report,"integrity":integrity_report,"operational_timeline":operational_timeline,"operational_summary":operational_summary}
 out.mkdir(parents=True,exist_ok=True)
 for name in ("index.html","app.js","styles.css","README.md"): shutil.copy2(ROOT/name,out/name)
 tmp=out/"data.json.tmp"; tmp.write_text(json.dumps(data,indent=2,sort_keys=True)+"\n",encoding="utf-8"); tmp.replace(out/"data.json")
 return data
def main():
 p=argparse.ArgumentParser(description=__doc__); p.add_argument("--repository-config",default="config/repositories.json"); p.add_argument("--state-dir",default="data/ingestion"); p.add_argument("--output-dir",default="dashboard-site"); p.add_argument("--platform-repo",default="Hrithikesh-Computer/github-research-visibility"); a=p.parse_args()
 d=build(a.repository_config,a.state_dir,a.output_dir,a.platform_repo); print(json.dumps({"repositories":d["pipeline"]["repository_count"],"changes":d["pipeline"]["engineering_change_count"],"evidence":d["pipeline"]["evidence_count"],"content":d["pipeline"]["content_asset_count"],"media":d["pipeline"]["media_asset_count"],"private_sources_included":False,"publishing":False},indent=2))
if __name__=="__main__": main()

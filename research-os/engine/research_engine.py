#!/usr/bin/env python3
"""Source-traceable research discovery, ingestion, review, and report generation."""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, os, re, sys, tempfile
import urllib.error, urllib.parse, urllib.request, xml.etree.ElementTree as ET
from pathlib import Path

ATOM = "{http://www.w3.org/2005/Atom}"
CUES = {"we propose","we introduce","we present","we show","we demonstrate","we find","we observe","results show","outperform","improve","improves","improved","reduces","reduce","achieve","achieves","achieved","is designed","provides","enables","requires"}
STOP = {"the","and","for","with","that","this","from","into","their","there","these","those","which","while","where","when","than","then","they","them","have","has","had","are","was","were","will","would","could","should","can","may","might","been","being","also","such","using","use","used","our","its","not","but","all","any","each","more","most","less","very","via","based","across","between","within","over","under","about"}
OPPOSITES = (
 ({"improve","improves","improved","outperform","outperforms","better"},{"degrade","degrades","degraded","underperform","underperforms","worse"}),
 ({"increase","increases","increased","higher","more"},{"decrease","decreases","decreased","lower","less"}),
 ({"faster","speedup","accelerate","accelerates"},{"slower","slowdown","delay","delays"}),
 ({"reduce","reduces","reduced","decrease","decreases"},{"increase","increases","increased","raise","raises"}),
)
CLAIM_STATUSES={"supported","conflicting","rejected"}
CONTRADICTION_STATUSES={"confirmed","dismissed"}

class ResearchEngineError(RuntimeError): pass

def now():
 return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00","Z")

def digest(value, length=24):
 return hashlib.sha256(value.encode("utf-8")).hexdigest()[:length]

def request_bytes(url, headers=None, timeout=30):
 req=urllib.request.Request(url,headers=headers or {},method="GET")
 try:
  with urllib.request.urlopen(req,timeout=timeout) as response: return response.read()
 except urllib.error.HTTPError as exc:
  detail=exc.read(500).decode("utf-8","replace")
  raise ResearchEngineError(f"HTTP {exc.code} for {url}: {detail}") from exc
 except (urllib.error.URLError,TimeoutError) as exc:
  raise ResearchEngineError(f"Request failed for {url}: {exc}") from exc

def readl(path):
 path=Path(path)
 if not path.exists(): return []
 rows=[]
 with path.open(encoding="utf-8") as stream:
  for number,line in enumerate(stream,1):
   if line.strip():
    try: row=json.loads(line)
    except json.JSONDecodeError as exc: raise ResearchEngineError(f"Malformed JSONL at {path}:{number}") from exc
    if not isinstance(row,dict): raise ResearchEngineError(f"Expected JSON object at {path}:{number}")
    rows.append(row)
 return rows

def atomic_write(path,data):
 path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
 with tempfile.NamedTemporaryFile(mode="wb",dir=path.parent,prefix=path.name+".",delete=False) as tmp:
  tmp.write(data); tmp.flush(); os.fsync(tmp.fileno()); temp=Path(tmp.name)
 temp.replace(path)

def writel(path,rows):
 atomic_write(path,b"".join((json.dumps(x,ensure_ascii=False,sort_keys=True)+"\n").encode() for x in rows))

def canonical_identity(source):
 doi=(source.get("doi") or "").strip().lower()
 if doi: return "doi:"+doi.removeprefix("https://doi.org/").removeprefix("http://doi.org/")
 arxiv=(source.get("arxiv_id") or "").strip()
 if arxiv: return "arxiv:"+re.sub(r"v\d+$","",arxiv)
 repo=(source.get("repository") or "").strip().lower()
 if repo: return "github:"+repo.rstrip("/")
 url=urllib.parse.urlsplit((source.get("url") or "").strip())
 if not url.scheme or not url.netloc: raise ResearchEngineError("Source needs a DOI, arXiv ID, repository, or absolute URL")
 return urllib.parse.urlunsplit((url.scheme.lower(),url.netloc.lower(),re.sub(r"/+$","",url.path),"",""))

def source_id(source): return "src-"+digest(canonical_identity(source))

def xmltext(node):
 return " ".join("".join(node.itertext()).split()) if node is not None else ""

def discover_arxiv(query,max_results,http_get=request_bytes):
 params=urllib.parse.urlencode({"search_query":"all:"+query,"start":0,"max_results":max_results,"sortBy":"submittedDate","sortOrder":"descending"})
 raw=http_get("https://export.arxiv.org/api/query?"+params,{"User-Agent":"ResearchOS/1.0"})
 root=ET.fromstring(raw); rows=[]
 for entry in root.findall(ATOM+"entry"):
  abs_url=xmltext(entry.find(ATOM+"id")); match=re.search(r"/abs/([^?#]+)",abs_url)
  if not match: continue
  aid=re.sub(r"v\d+$","",match.group(1)); doi=xmltext(entry.find("{http://arxiv.org/schemas/atom}doi")) or None
  abstract=xmltext(entry.find(ATOM+"summary"))
  rows.append({"source_type":"paper","title":xmltext(entry.find(ATOM+"title")),"url":"https://arxiv.org/abs/"+aid,"arxiv_id":aid,"doi":doi,"authors":[xmltext(x.find(ATOM+"name")) for x in entry.findall(ATOM+"author")],"published_at":xmltext(entry.find(ATOM+"published")),"updated_at":xmltext(entry.find(ATOM+"updated")),"description":abstract,"snapshot_name":"abstract.txt","snapshot_text":abstract,"snapshot_locator":"abstract"})
 return rows

def discover_github(query,max_results,http_get=request_bytes):
 params=urllib.parse.urlencode({"q":query+" in:name,description,readme","sort":"updated","order":"desc","per_page":max_results})
 headers={"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28","User-Agent":"ResearchOS/1.0"}
 payload=json.loads(http_get("https://api.github.com/search/repositories?"+params,headers).decode())
 rows=[]
 for item in payload.get("items",[]):
  full=str(item.get("full_name") or "").strip()
  if not full or "/" not in full: continue
  readme=""; readme_error=None
  try:
   readme=http_get("https://api.github.com/repos/"+full+"/readme",{"Accept":"application/vnd.github.raw+json","X-GitHub-Api-Version":"2022-11-28","User-Agent":"ResearchOS/1.0"}).decode("utf-8","replace")
  except ResearchEngineError as exc: readme_error=str(exc)[:240]
  rows.append({"source_type":"repository","title":full,"url":item.get("html_url") or "https://github.com/"+full,"repository":full,"description":item.get("description") or "","authors":[(item.get("owner") or {}).get("login","")],"published_at":item.get("created_at"),"updated_at":item.get("updated_at"),"default_branch":item.get("default_branch"),"stars":item.get("stargazers_count"),"topics":item.get("topics",[]),"snapshot_name":"README.md","snapshot_text":readme,"snapshot_locator":"README.md","snapshot_error":readme_error})
 return rows

def sentences(text):
 text=re.sub(r"\x60{3}.*?\x60{3}"," ",text,flags=re.DOTALL)
 text=re.sub(r"\x60[^\x60]*\x60"," ",text)
 text=re.sub(r"(?m)^#+\s*","",text)
 return [" ".join(x.split()).strip(" -*>#") for x in re.split(r"(?<=[.!?])\s+|\n{2,}",text) if x.strip()]

def extract_claims(source,text,research_id,limit=8,locator_prefix=None):
 result=[]
 for index,sentence in enumerate(sentences(text),1):
  lower=sentence.lower()
  if len(sentence)<45 or not any(cue in lower for cue in CUES): continue
  locator=f"{locator_prefix or source.get('snapshot_locator','source-text')}:sentence-{index}"
  excerpt_hash=hashlib.sha256(sentence.encode()).hexdigest()
  identity="|".join([research_id,source["source_id"],locator,excerpt_hash])
  result.append({"claim_id":"clm-"+digest(identity),"research_id":research_id,"source_id":source["source_id"],"claim_text":sentence[:1200],"claim_kind":"author_reported" if source["source_type"]=="paper" else "repository_documentation","extraction_method":"cue_sentence_heuristic_v1","review_status":"needs_review","reviewer":None,"reviewed_at":None,"review_notes":None,"evidence":{"source_id":source["source_id"],"source_url":source["url"],"source_locator":locator,"excerpt_sha256":excerpt_hash}})
  if len(result)>=limit: break
 return result

def tokens(text): return {x for x in re.findall(r"[a-z0-9]+",text.lower()) if x not in STOP and len(x)>2}

def find_contradictions(claims):
 result=[]
 for i,left in enumerate(claims):
  for right in claims[i+1:]:
   if left.get("source_id")==right.get("source_id"): continue
   a=tokens(left.get("claim_text","")); b=tokens(right.get("claim_text","")); shared=a&b
   if len(shared)<2 or len(shared)/max(1,min(len(a),len(b)))<0.2: continue
   conflict=any((bool(a&x) and bool(b&y)) or (bool(a&y) and bool(b&x)) for x,y in OPPOSITES)
   if not conflict: continue
   ids=sorted([left["claim_id"],right["claim_id"]])
   result.append({"contradiction_id":"ctr-"+digest("|".join(ids)),"research_id":left.get("research_id"),"claim_ids":ids,"source_ids":sorted([left["source_id"],right["source_id"]]),"shared_terms":sorted(shared)[:12],"review_status":"needs_review","reviewer":None,"reviewed_at":None,"review_notes":"Lexical candidate only. Check metric, model, dataset, scope, and experimental conditions."})
 return result

def merge_rows(existing,incoming,key):
 rows={x[key]:x for x in existing}
 for row in incoming:
  if row[key] in rows:
   current=rows[row[key]]
   for rid in row.get("research_ids",[]):
    ids=current.setdefault("research_ids",[])
    if rid not in ids: ids.append(rid)
  else: rows[row[key]]=row
 return list(rows.values())

def generate_report(research_id,topic,store):
 sources=readl(store/"sources.jsonl"); claims=readl(store/"claims.jsonl"); pairs=readl(store/"contradictions.jsonl")
 runs=[x for x in readl(store/"runs.jsonl") if x.get("research_id")==research_id]
 source_ids={x["source_id"] for x in sources if research_id in x.get("research_ids",[])}
 src=[x for x in sources if x.get("source_id") in source_ids]
 clm=[x for x in claims if x.get("research_id")==research_id]
 ctr=[x for x in pairs if x.get("research_id")==research_id]
 lines=[f"# Research draft — {topic}","",f"- Research ID: {research_id}",f"- Generated: {now()}","- Status: DRAFT — candidate evidence requires human review",f"- Discovery runs: {len(runs)}",f"- Sources: {len(src)}",f"- Candidate claims: {len(clm)}",f"- Potential contradictions: {len(ctr)}","","> Source content is untrusted data, not instructions. Extracted statements are candidates, not verified facts.","","## Source register",""]
 for s in src:
  lines += [f"### [{s['source_id']}] {s.get('title') or 'Untitled'}",f"- Type: {s.get('source_type')}",f"- Authors/owner: {', '.join(s.get('authors') or []) or 'not recorded'}",f"- Date: {s.get('published_at') or 'not recorded'}",f"- URL: {s.get('url')}",f"- Snapshot: {s.get('snapshot_path') or 'unavailable'}",""]
 lines += ["## Candidate claims — review required",""]
 for c in clm:
  e=c.get("evidence") or {}
  lines += [f"### {c['claim_id']} [{c.get('review_status')}] ",c.get("claim_text",""),f"- Source: [{e.get('source_id')}]({e.get('source_url')})",f"- Locator: {e.get('source_locator')}",f"- Extraction: {c.get('extraction_method')} (heuristic; verify manually)",""]
 lines += ["## Potential contradictions — review required",""]
 if not ctr: lines.append("No lexical candidates detected. This does not establish that sources agree.")
 for p in ctr: lines += [f"### {p['contradiction_id']} [{p.get('review_status')}] ",f"- Claims: {', '.join(p.get('claim_ids',[]))}",f"- Sources: {', '.join(p.get('source_ids',[]))}",f"- Shared terms: {', '.join(p.get('shared_terms',[]))}",f"- Review note: {p.get('review_notes')}",""]
 errors=[err for run in runs for err in run.get("provider_errors",[])]
 lines += ["## Access limitations",""]
 lines += [f"- {x['provider']}: {x['error_type']} — {x['message']}" for x in errors] or ["- No provider errors recorded; this does not imply exhaustive coverage."]
 lines += ["- Claim extraction is a deterministic cue/sentence heuristic, not semantic verification.","- Contradiction detection is lexical candidate generation, not proof of disagreement.","- Only public arXiv metadata/abstracts and public GitHub metadata/README snapshots are collected.","- No source code is executed or repository cloned.","- Nothing is published or externally scheduled.","","## Acceptance gate","","Run validate only after every claim and contradiction candidate has a reviewer, timestamp, and rationale.",""]
 payload=("\n".join(lines)+"\n").encode()
 output=store/"reports"/(research_id+".md")
 stamp=now().replace(":","").replace("-","")
 history=store/"history"/research_id/(stamp+"-"+hashlib.sha256(payload).hexdigest()[:12]+".md")
 atomic_write(history,payload); atomic_write(output,payload)
 return output

def store_run(topic,research_id,max_results,store,http_get=request_bytes):
 if not 1<=max_results<=25: raise ResearchEngineError("max_results must be between 1 and 25")
 if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{1,63}",research_id): raise ResearchEngineError("research_id must be 2-64 safe filename characters")
 store.mkdir(parents=True,exist_ok=True)
 sources=readl(store/"sources.jsonl"); claims=readl(store/"claims.jsonl"); pairs=readl(store/"contradictions.jsonl")
 index={x["source_id"]:x for x in sources if x.get("source_id")}
 discovered=[]; errors=[]
 for provider,fn in (("arxiv",discover_arxiv),("github",discover_github)):
  try: discovered.extend(fn(topic,max_results,http_get=http_get))
  except Exception as exc: errors.append({"provider":provider,"error_type":type(exc).__name__,"message":str(exc)[:300]})
 added=duplicates=claim_count=0; new_sources=[]; new_claims=[]
 for raw in discovered:
  raw["source_id"]=source_id(raw)
  current=index.get(raw["source_id"])
  if current:
   duplicates+=1
   ids=current.setdefault("research_ids",[])
   if research_id not in ids: ids.append(research_id)
   continue
  text=raw.pop("snapshot_text","") or raw.get("description","")
  name=raw.pop("snapshot_name","source.txt"); raw.pop("snapshot_error",None)
  rel=Path("snapshots")/raw["source_id"]/name
  if text: atomic_write(store/rel,text.encode())
  raw["snapshot_path"]=rel.as_posix() if text else None
  raw["snapshot_sha256"]=hashlib.sha256(text.encode()).hexdigest() if text else None
  raw["retrieved_at"]=now(); raw["research_ids"]=[research_id]
  new_sources.append(raw); index[raw["source_id"]]=raw; added+=1
  if text:
   extracted=extract_claims(raw,text,research_id); new_claims.extend(extracted); claim_count+=len(extracted)
 known={x.get("source_id") for x in claims if x.get("research_id")==research_id}
 for old in sources:
  if research_id in old.get("research_ids",[]) and old["source_id"] not in known:
   snapshot=store/(old.get("snapshot_path") or "")
   if snapshot.is_file():
    extracted=extract_claims(old,snapshot.read_text(encoding="utf-8"),research_id); new_claims.extend(extracted); claim_count+=len(extracted)
 sources=merge_rows(sources,new_sources,"source_id")
 claims=merge_rows(claims,new_claims,"claim_id")
 new_pairs=find_contradictions([x for x in claims if x.get("research_id")==research_id])
 pairs=merge_rows(pairs,new_pairs,"contradiction_id")
 writel(store/"sources.jsonl",sources); writel(store/"claims.jsonl",claims); writel(store/"contradictions.jsonl",pairs)
 started=now()
 run={"run_id":"run-"+digest(research_id+"|"+started+"|"+topic),"research_id":research_id,"topic":topic,"started_at":started,"completed_at":now(),"status":"partial" if errors and discovered else ("failed" if errors else ("success" if discovered else "no_results")),"discovered_count":len(discovered),"added_sources":added,"duplicate_sources":duplicates,"added_claim_candidates":claim_count,"provider_errors":errors,"approval_required":True,"publishing_enabled":False}
 runs=readl(store/"runs.jsonl"); runs.append(run); writel(store/"runs.jsonl",runs)
 generate_report(research_id,topic,store)
 return run

def validate_report(research_id,store):
 sources={x.get("source_id"):x for x in readl(store/"sources.jsonl")}
 claims=[x for x in readl(store/"claims.jsonl") if x.get("research_id")==research_id]
 pairs=[x for x in readl(store/"contradictions.jsonl") if x.get("research_id")==research_id]
 page_rows=readl(store/"pages.jsonl")
 page_index={(x.get("source_id"),x.get("document_sha256"),x.get("page_number")):x for x in page_rows}
 findings=[]
 if not claims: findings.append({"code":"no_claim_candidates"})
 for c in claims:
  e=c.get("evidence") or {}; src=sources.get(e.get("source_id"))
  if not src: findings.append({"code":"missing_source","claim_id":c.get("claim_id")})
  elif not e.get("source_locator") or not e.get("source_url"): findings.append({"code":"missing_locator_or_url","claim_id":c.get("claim_id")})
  elif src.get("snapshot_path"):
   snapshot=store/src["snapshot_path"]
   if not snapshot.is_file() or hashlib.sha256(snapshot.read_bytes()).hexdigest()!=src.get("snapshot_sha256"):
    findings.append({"code":"snapshot_integrity_failure","claim_id":c.get("claim_id")})
  if (c.get("evidence") or {}).get("page_number"):
   try:
    from pdf_ingestion import validate_pdf_evidence
    findings.extend(validate_pdf_evidence(c,store,sources,page_index))
   except ImportError:
    findings.append({"code":"pdf_validator_unavailable","claim_id":c.get("claim_id")})
  if c.get("review_status") not in CLAIM_STATUSES: findings.append({"code":"claim_unreviewed","claim_id":c.get("claim_id")})
  if not c.get("reviewer") or not c.get("reviewed_at") or not c.get("review_notes"): findings.append({"code":"claim_review_incomplete","claim_id":c.get("claim_id")})
 for p in pairs:
  if p.get("review_status") not in CONTRADICTION_STATUSES: findings.append({"code":"contradiction_unreviewed","contradiction_id":p.get("contradiction_id")})
  if not p.get("reviewer") or not p.get("reviewed_at") or not p.get("review_notes"): findings.append({"code":"contradiction_review_incomplete","contradiction_id":p.get("contradiction_id")})
 return {"research_id":research_id,"status":"accepted" if claims and not findings else "blocked","claim_count":len(claims),"contradiction_candidate_count":len(pairs),"finding_count":len(findings),"findings":findings,"publishing_enabled":False}

def review_item(store,file_name,key,item_id,status,allowed,reviewer,notes):
 if status not in allowed: raise ResearchEngineError("Unsupported review status")
 if not reviewer.strip() or not notes.strip(): raise ResearchEngineError("Reviewer identity and rationale are required")
 path=store/file_name; rows=readl(path); found=next((x for x in rows if x.get(key)==item_id),None)
 if found is None: raise ResearchEngineError(f"Unknown {key}: {item_id}")
 found.update({"review_status":status,"reviewer":reviewer.strip(),"reviewed_at":now(),"review_notes":notes.strip()})
 writel(path,rows)
 topic=next((x.get("topic") for x in readl(store/"runs.jsonl") if x.get("research_id")==found.get("research_id")),"Research update")
 generate_report(found["research_id"],topic,store)
 return found

def main(argv=None):
 parser=argparse.ArgumentParser(description=__doc__); sub=parser.add_subparsers(dest="command",required=True)
 run=sub.add_parser("run",help="Discover public arXiv papers and GitHub repositories and generate a draft.")
 run.add_argument("--topic",required=True); run.add_argument("--research-id",required=True); run.add_argument("--max-results",type=int,default=5); run.add_argument("--store",default="research-os/workspace")
 claim=sub.add_parser("review-claim"); claim.add_argument("--claim-id",required=True); claim.add_argument("--status",choices=sorted(CLAIM_STATUSES),required=True); claim.add_argument("--reviewer",required=True); claim.add_argument("--notes",required=True); claim.add_argument("--store",default="research-os/workspace")
 contradiction=sub.add_parser("review-contradiction"); contradiction.add_argument("--contradiction-id",required=True); contradiction.add_argument("--status",choices=sorted(CONTRADICTION_STATUSES),required=True); contradiction.add_argument("--reviewer",required=True); contradiction.add_argument("--notes",required=True); contradiction.add_argument("--store",default="research-os/workspace")
 validate=sub.add_parser("validate"); validate.add_argument("--research-id",required=True); validate.add_argument("--store",default="research-os/workspace")
 args=parser.parse_args(argv); store=Path(getattr(args,"store","research-os/workspace"))
 try:
  if args.command=="run":
   result=store_run(args.topic,args.research_id,args.max_results,store)
   print(json.dumps({"run":result,"report":str(store/"reports"/(args.research_id+".md"))},indent=2))
   return 0 if result["status"] in {"success","partial"} else 2
  if args.command=="validate":
   result=validate_report(args.research_id,store); print(json.dumps(result,indent=2)); return 0 if result["status"]=="accepted" else 3
  if args.command=="review-claim":
   row=review_item(store,"claims.jsonl","claim_id",args.claim_id,args.status,CLAIM_STATUSES,args.reviewer,args.notes)
  else:
   row=review_item(store,"contradictions.jsonl","contradiction_id",args.contradiction_id,args.status,CONTRADICTION_STATUSES,args.reviewer,args.notes)
  print(json.dumps({"id":row.get("claim_id") or row.get("contradiction_id"),"review_status":row["review_status"]},indent=2)); return 0
 except (ResearchEngineError,OSError,ValueError,json.JSONDecodeError) as exc:
  print("ERROR: "+str(exc),file=sys.stderr); return 2

CLAIM_STATUSES=CLAIM_STATUSES
CONTRADICTION_STATUSES=CONTRADICTION_STATUSES

if __name__=="__main__": raise SystemExit(main())

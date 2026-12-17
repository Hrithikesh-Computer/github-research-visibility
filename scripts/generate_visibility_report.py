#!/usr/bin/env python3
"""Evidence-led weekly social-draft review generator. Never publishes or schedules."""
import base64, datetime as dt, json, os, re, urllib.error, urllib.parse, urllib.request

TOKEN=os.environ["GITHUB_TOKEN"]
CENTRAL=os.environ["GITHUB_REPOSITORY"]
OWNER=os.environ.get("GITHUB_OWNER",CENTRAL.split("/")[0])
API="https://api.github.com"
H={"Accept":"application/vnd.github+json","Authorization":f"Bearer {TOKEN}","X-GitHub-Api-Version":"2022-11-28","User-Agent":"github-research-visibility"}

def api(path,method="GET",payload=None):
    data=json.dumps(payload).encode() if payload is not None else None
    req=urllib.request.Request(API+path,data=data,headers=H,method=method)
    try:
        with urllib.request.urlopen(req,timeout=30) as response:
            raw=response.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        if exc.code==404: return None
        raise RuntimeError(f"GitHub API {exc.code} for {path}: {exc.read().decode('utf-8','replace')}") from exc

def public_repositories():
    repos=[]; page=1
    while len(repos)<1000:
        batch=api(f"/users/{urllib.parse.quote(OWNER)}/repos?type=public&sort=updated&per_page=100&page={page}") or []
        repos.extend(batch)
        if len(batch)<100: break
        page+=1
    return sorted([r for r in repos if not r.get("archived") and not r.get("fork")],key=lambda r:r.get("pushed_at") or "",reverse=True)

def clean_text(value,limit):
    value=re.sub(r"\x60{3}.*?\x60{3}"," ",value or "",flags=re.S)
    value=re.sub(r"!\[[^]]*\]\([^)]*\)"," ",value)
    value=re.sub(r"\[([^]]+)\]\([^)]*\)",r"\1",value)
    value=re.sub(r"[#>*_\x60]"," ",value)
    value=re.sub(r"\s+"," ",value).strip()
    return value[:limit]+("…" if len(value)>limit else "")

def readme_for(repo):
    branch=repo.get("default_branch") or "main"
    data=api(f"/repos/{repo['full_name']}/readme?ref={urllib.parse.quote(branch)}")
    if not data or not data.get("content"): return ""
    try: return base64.b64decode(data["content"]).decode("utf-8","replace")
    except (ValueError,KeyError): return ""

def collect_evidence(repo):
    full=repo["full_name"]
    languages=api(f"/repos/{full}/languages") or {}
    commits=api(f"/repos/{full}/commits?per_page=3") or []
    records=[]
    for item in commits[:3]:
        sha=item.get("sha")
        if not sha: continue
        detail=api(f"/repos/{full}/commits/{sha}") or {}
        message=(detail.get("commit",{}).get("message") or "Commit").splitlines()[0]
        files=detail.get("files") or []
        names=[x.get("filename","") for x in files if x.get("filename")]
        patches=[f"{x.get('filename')}: {(x.get('patch') or '')[:650]}" for x in files[:8] if x.get("patch")]
        records.append({"sha":sha,"message":message,"url":item.get("html_url",""),"files":names[:12],"patch":"\n".join(patches)[:2200]})
    return {"languages":sorted(languages,key=languages.get,reverse=True)[:6],"readme":clean_text(readme_for(repo),3600),"commits":records}

def evidence_block(repo,ev):
    out=[f"### [{repo['full_name']}]({repo['html_url']})",f"Description: {repo.get('description') or 'Not supplied.'}","Languages: "+(", ".join(ev["languages"]) or "Not reported."),"README context: "+(ev["readme"] or "No readable README returned."),"Recent implementation evidence:"]
    if not ev["commits"]: out.append("- No recent commits returned.")
    for c in ev["commits"]:
        out.append(f"- [{c['message']}]({c['url']})")
        if c["files"]: out.append("  Changed paths: "+", ".join(c["files"]))
        if c["patch"]: out.extend(["  Available diff excerpt (inspect source before claims):",c["patch"]])
    return "\n".join(out)

def main():
    today=dt.datetime.now(dt.timezone.utc).date().isoformat()
    repos=public_repositories()
    researched=[(r,collect_evidence(r)) for r in repos]
    active=[(r,e) for r,e in researched if e["commits"]][:3]
    if active:
        signals=[]
        for r,e in active:
            c=e["commits"][0]; changed=", ".join(c["files"][:5]) or "changed files not exposed"
            signals.append(f"- **{r['name']}**: latest recorded change: “{c['message']}”; changed paths: {changed}. [Inspect commit]({c['url']}). Confirm problem, rationale, and validation from source.")
        r,e=active[0]; c=e["commits"][0]
        focus=f"{r['name']}: {c['message']}"; proof=c["url"]
        paths=", ".join(c["files"][:5]) or "the linked commit"
        context=e["readme"][:900] or r.get("description") or "repository documentation"
    else:
        signals=["No recent commit evidence was available in this scan."]
        focus="engineering work documented across my public repositories"; proof=""; paths="repository documentation"; context="repository documentation"
    proof_line=f" Source evidence: {proof}" if proof else ""
    inventory="\n".join(f"- [{r['name']}]({r['html_url']})" for r in repos) or "- No public repositories found."
    blocks=[evidence_block(r,e) for r,e in researched]
    lines=[
      f"# Weekly GitHub research visibility review — {today}","",
      "## Scan coverage and method",
      f"Discovered **{len(repos)} non-archived, non-fork public repositories** for **{OWNER}** at run time.",
      "For each repository this run reads GitHub language metadata, the README, up to three recent commits, changed paths, and available diff excerpts. GitHub may omit patches for large or binary files.",
      "This is evidence gathering, not an independent code audit, test run, benchmark, or proof of production impact. Private repositories are not scanned.","",
      "## Weekly research signals",*signals,"",
      "## Platform drafts — editorial starting points",
      "Drafts use current public repository evidence but leave motivation, architecture, outcomes, and validation for the author to verify.","",
      "### LinkedIn",
      f"This week's public engineering work includes **{focus}**. The visible change touches {paths}.",
      f"\nThe repository describes its context as: {context}",
      "\nBefore publishing, add the concrete problem and constraints, why this approach was chosen over alternatives, and test/evaluation evidence. Do not imply impact or production deployment without evidence.",
      f"\n{proof_line}",
      "\n**Discussion question:** What evidence would you want before trusting this design in a production system?","",
      "### X thread",
      f"1/ A small engineering research note from this week's public work: {focus}.",
      f"2/ The visible change is in {paths}. [Source commit]({proof})" if proof else "2/ No source commit link was available.",
      "3/ Explain the problem, constraints, trade-offs, and validation; confirm these details before making technical claims.",
      "4/ I’m documenting evidence and unknowns—not treating a commit message as proof of an outcome.","",
      "### Instagram carousel",
      "1. The problem — state the user/system pain and cite where it is documented.",
      "2. The constraint — show the relevant README or code location.",
      "3. The implementation — explain changed paths and link the source commit.",
      "4. The trade-off — include an alternative considered and why it was not selected (author input required).",
      "5. Validation — show tests/measurements, or state that validation is not documented.","",
      "### DEV / Hashnode article brief",
      f"**Working angle:** “{focus}: problem, implementation, and evidence.”",
      "Structure: README context; exact code change and linked paths; architecture/algorithm explanation; alternatives and trade-offs; tests/benchmarks actually run; limitations and next questions. The scan does not infer test results or production outcomes.","",
      "### Threads",
      f"Research note from this week's GitHub activity: {focus}. The public diff gives a starting point ({paths}), but the useful explanation is the problem, trade-off, and validation behind it. I’m keeping evidence and unknowns visible rather than overstating what a commit proves.{proof_line}","",
      "## Repository evidence",*blocks,"",
      "## Public repository inventory",inventory,"",
      "## Author review checklist",
      "- [ ] Open README and source commit links; confirm the interpretation.",
      "- [ ] Verify problem statement, design rationale, and outcome claims.",
      "- [ ] Add tests, benchmarks, screenshots, or validation only where they exist.",
      "- [ ] Remove confidential, customer, employer, or security-sensitive details.",
      "- [ ] Approve LinkedIn draft.","- [ ] Approve X thread.","- [ ] Approve Instagram carousel.","- [ ] Approve DEV / Hashnode article brief.","- [ ] Approve Threads draft.","",
      "## Publishing safety",
      "**This workflow only creates a GitHub review issue. It does not publish, schedule, or send content.** Checking boxes or commenting does not trigger publication. Any future publishing integration must be separately configured and require explicit approval for the specific content and destination.","",
      "---","_Generated from public GitHub metadata, README files, recent commit metadata, changed paths, and available diff excerpts. Review source links before relying on any statement._"
    ]
    title=f"Weekly research visibility review — {today}"
    existing=api(f"/repos/{CENTRAL}/issues?state=all&per_page=100") or []
    body="\n".join(lines)
    prior=next((i for i in existing if i.get("title")==title),None)
    if prior:
        issue=api(f"/repos/{CENTRAL}/issues/{prior['number']}",method="PATCH",payload={"body":body})
        print(f"Updated review issue: {issue.get('html_url')}")
    else:
        issue=api(f"/repos/{CENTRAL}/issues",method="POST",payload={"title":title,"body":body})
        print(f"Created review issue: {issue.get('html_url')}")

if __name__=="__main__": main()

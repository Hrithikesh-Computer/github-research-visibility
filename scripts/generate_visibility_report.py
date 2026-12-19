#!/usr/bin/env python3
"""Collect public GitHub evidence; use the Actions token only for the private review issue."""
import base64, datetime as dt, email.utils, json, os, re, socket, sys, time, urllib.error, urllib.parse, urllib.request

TOKEN=os.environ.get("GITHUB_TOKEN","")
CENTRAL=os.environ.get("GITHUB_REPOSITORY","local/test")
OWNER=os.environ.get("GITHUB_OWNER",CENTRAL.split("/")[0])
API="https://api.github.com"
BASE_HEADERS={"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28","User-Agent":"github-research-visibility"}
AUTH_HEADERS={**BASE_HEADERS,"Authorization":f"Bearer {TOKEN}"}

def _retry_delay(headers, attempt):
    """Return a bounded Retry-After/rate-limit delay or exponential backoff."""
    headers = headers or {}
    retry_after = headers.get("Retry-After")
    if retry_after:
        try:
            return min(60.0, max(0.0, float(retry_after)))
        except (TypeError, ValueError):
            try:
                retry_at = email.utils.parsedate_to_datetime(retry_after)
                delay = (retry_at - dt.datetime.now(retry_at.tzinfo)).total_seconds()
                return min(60.0, max(0.0, delay))
            except (TypeError, ValueError, OverflowError):
                pass
    if headers.get("X-RateLimit-Remaining") == "0":
        try:
            delay = float(headers.get("X-RateLimit-Reset")) - time.time()
            return min(60.0, max(0.0, delay))
        except (TypeError, ValueError):
            pass
    return min(float(2 ** attempt), 8.0)


def _is_retryable_http_error(exc):
    status = getattr(exc, "code", None)
    headers = getattr(exc, "headers", None) or {}
    if status == 403:
        return bool(headers.get("Retry-After")) or headers.get("X-RateLimit-Remaining") == "0"
    return status in (408, 425, 429, 500, 502, 503, 504)


def request(path,headers,method="GET",payload=None):
    """Call GitHub with bounded retries for transient failures; never retry 404s."""
    data = json.dumps(payload).encode() if payload is not None else None
    attempts = max(1, int(os.environ.get("GITHUB_API_MAX_ATTEMPTS", "4")))
    timeout = max(1.0, float(os.environ.get("GITHUB_API_TIMEOUT", "30")))
    retry_safe = method.upper() in {"GET", "HEAD", "OPTIONS", "PUT", "DELETE"}
    for attempt in range(attempts):
        req = urllib.request.Request(API + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                raw = response.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            if retry_safe and _is_retryable_http_error(exc) and attempt < attempts - 1:
                delay = _retry_delay(exc.headers, attempt)
                print(f"Transient GitHub API HTTP {exc.code} for {path}; retrying in {delay:.1f}s.", file=sys.stderr)
                time.sleep(delay)
                continue
            detail = exc.read().decode("utf-8", "replace")
            raise RuntimeError(f"GitHub API {exc.code} for {path}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, socket.timeout, ConnectionError) as exc:
            if retry_safe and attempt < attempts - 1:
                delay = min(float(2 ** attempt), 8.0)
                print(f"Transient GitHub API transport error for {path}; retrying in {delay:.1f}s.", file=sys.stderr)
                time.sleep(delay)
                continue
            raise RuntimeError(f"GitHub API transport failure for {path} after {attempts} attempts: {exc}") from exc
    raise RuntimeError(f"GitHub API request failed after {attempts} attempts: {path}")
def public_api(path):
    return request(path,BASE_HEADERS)

def api(path,method="GET",payload=None):
    """Authenticated calls are reserved for the central private repository."""
    if not TOKEN:
        raise RuntimeError("GITHUB_TOKEN is required for central issue creation/update")
    return request(path,AUTH_HEADERS,method,payload)

def public_repositories():
    repos=[]; page=1
    while len(repos)<1000:
        batch=public_api(f"/users/{urllib.parse.quote(OWNER)}/repos?type=public&sort=updated&per_page=100&page={page}") or []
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
    data=public_api(f"/repos/{repo['full_name']}/readme?ref={urllib.parse.quote(branch)}")
    if not data or not data.get("content"): return ""
    try: return base64.b64decode(data["content"]).decode("utf-8","replace")
    except (ValueError,KeyError): return ""

def score_commit(files, message=""):
    """Heuristic triage only; never a measure of correctness or impact."""
    paths=[(p or "").lower() for p in files]
    if not paths: return 0
    code_ext=(".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".go", ".rs", ".cpp", ".c", ".cs", ".rb", ".php", ".sh")
    code=sum(any(p.endswith(ext) for ext in code_ext) for p in paths)
    tests=sum(("test" in p or "spec" in p) for p in paths)
    config=sum(any(k in p for k in ("workflow", "docker", "pyproject", "requirements", "package.json", "config", ".yml", ".yaml")) for p in paths)
    docs=sum(any(k in p for k in ("readme", "docs/", ".md", ".rst")) for p in paths)
    score=min(8, code*2 + min(tests,2) + min(config,1) - (2 if docs and not code and not tests and not config else 0))
    if re.search(r"(fix|security|regression|retry|timeout|race|memory|latency|reliab|schema|validation|invariant|contract)",message,re.I): score=min(8,score+1)
    return max(0,score)

def collect_evidence(repo):
    full=repo["full_name"]
    languages=public_api(f"/repos/{full}/languages") or {}
    commits=public_api(f"/repos/{full}/commits?per_page=8") or []
    records=[]
    for item in commits[:8]:
        sha=item.get("sha")
        if not sha: continue
        detail=public_api(f"/repos/{full}/commits/{sha}") or {}
        commit=detail.get("commit",{})
        message=(commit.get("message") or "Commit").splitlines()[0]
        files=detail.get("files") or []
        names=[x.get("filename","") for x in files if x.get("filename")]
        patches=[{"filename":x.get("filename",""),"status":x.get("status","modified"),"additions":x.get("additions",0),"deletions":x.get("deletions",0),"patch":(x.get("patch") or "")[:1800]} for x in files[:10]]
        records.append({"sha":sha,"message":message,"url":item.get("html_url",""),"files":names[:16],"patches":patches,"stats":detail.get("stats") or {},"author_date":commit.get("author",{}).get("date",""),"research_score":score_commit(names,message)})
    records.sort(key=lambda x:(x["research_score"],x.get("author_date","")),reverse=True)
    return {"languages":sorted(languages,key=languages.get,reverse=True)[:6],"readme":clean_text(readme_for(repo),4200),"commits":records}

def main():
    today=dt.datetime.now(dt.timezone.utc).date().isoformat()
    repos=public_repositories()
    researched=[(r,collect_evidence(r)) for r in repos]
    active=[(r,e) for r,e in researched if e["commits"]][:3]
    lines=[f"# Weekly GitHub research visibility review — {today}","",f"Discovered **{len(repos)} non-archived, non-fork public repositories** for **{OWNER}**.","Public repository discovery and evidence reads are unauthenticated; the Actions token is used only to write this private repository issue.","The scan reads language metadata, README context, up to eight recent commits, changed paths, aggregate stats, and available patch excerpts.","GitHub may omit patches for large/binary files. This is evidence gathering, not an independent audit, test run, benchmark, or proof of production impact.","","## Research signals"]
    for repo,ev in active:
        c=ev["commits"][0]
        lines += [f"### {repo['full_name']}",f"- Commit: [{c['message']}]({c['url']})",f"- Changed paths: {', '.join(c['files']) or 'not exposed'}",f"- Diff stats: +{c['stats'].get('additions',0)} / -{c['stats'].get('deletions',0)}","- Available diff excerpts:"]
        for p in c["patches"][:4]:
            if p["patch"]: lines.append(f"  - {p['filename']} ({p['status']}): {p['patch'][:1000]}")
        lines.append("")
    if not active: lines += ["No recent commit evidence was available in this scan.",""]
    lines += ["## Repository evidence"]
    for repo,ev in researched:
        lines += [f"### [{repo['full_name']}]({repo['html_url']})",f"Description: {repo.get('description') or 'Not supplied.'}","Languages: "+(", ".join(ev["languages"]) or "Not reported."),"README context: "+(ev["readme"] or "No readable README returned.")]
        for c in ev["commits"]: lines.append(f"- [{c['message']}]({c['url']}) — {', '.join(c['files']) or 'changed paths not exposed'}")
        lines.append("")
    lines += ["## Manual review checklist","- [ ] Inspect the linked commit and source files.","- [ ] Confirm the problem statement and design rationale from first-hand knowledge.","- [ ] Confirm tests/benchmarks actually run; do not infer them from file names.","- [ ] Remove confidential, customer, employer, or security-sensitive details.","- [ ] Approve each platform draft separately.","","## Publishing safety","**This workflow creates review material only. It never publishes, schedules, or sends content.**"]
    title=f"Weekly research visibility evidence — {today}"
    body="\n".join(lines)
    existing=api(f"/repos/{CENTRAL}/issues?state=all&per_page=100") or []
    prior=next((i for i in existing if i.get("title")==title),None)
    if prior: issue=api(f"/repos/{CENTRAL}/issues/{prior['number']}",method="PATCH",payload={"body":body})
    else: issue=api(f"/repos/{CENTRAL}/issues",method="POST",payload={"title":title,"body":body})
    print(f"Created/updated evidence issue: {issue.get('html_url')}")

if __name__=="__main__": main()
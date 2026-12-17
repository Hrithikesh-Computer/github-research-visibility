#!/usr/bin/env python3
"""Create a weekly, evidence-linked social-draft review issue. Never publishes."""
import datetime as dt
import json
import os
import urllib.error
import urllib.parse
import urllib.request

TOKEN = os.environ["GITHUB_TOKEN"]
CENTRAL = os.environ["GITHUB_REPOSITORY"]
OWNER = os.environ.get("GITHUB_OWNER", CENTRAL.split("/")[0])
API = "https://api.github.com"
HEADERS = {
    "Accept": "application/vnd.github+json",
    "Authorization": f"Bearer {TOKEN}",
    "X-GitHub-Api-Version": "2022-11-28",
    "User-Agent": "github-research-visibility",
}

def api(path, method="GET", payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(API + path, data=data, headers=HEADERS, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            raw = response.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise RuntimeError(f"GitHub API {exc.code} for {path}: {detail}") from exc

def public_repositories():
    repos, page = [], 1
    while True:
        batch = api(f"/users/{urllib.parse.quote(OWNER)}/repos?type=public&sort=updated&per_page=100&page={page}")
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    return [r for r in repos if not r.get("archived") and not r.get("fork")]

def collect_evidence(repo):
    full = repo["full_name"]
    commits = api(f"/repos/{full}/commits?per_page=5")
    recent = []
    for c in commits[:5]:
        msg = c.get("commit", {}).get("message", "").splitlines()[0]
        recent.append((msg, c.get("html_url", "")))
    return recent

def main():
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    repos = public_repositories()
    lines = [
        f"# Weekly GitHub research visibility review — {today}",
        "",
        "## Scope and evidence",
        f"Discovered {len(repos)} non-archived, non-fork public repositories for **{OWNER}**. ",
        "The list is discovered at run time; this issue records recent commit evidence, not an endorsement or independent validation of claims.",
        "",
    ]
    evidence = []
    for repo in repos:
        recent = collect_evidence(repo)
        lines += [f"### [{repo['full_name']}]({repo['html_url']})", repo.get("description") or "_No repository description._"]
        if recent:
            for msg, url in recent:
                lines.append(f"- [{msg}]({url})")
                evidence.append((repo["full_name"], msg, url))
        else:
            lines.append("- No commits returned in the recent-commit window.")
        lines.append("")

    evidence_lines = "\n".join(
        f"- **{name}** — {msg} ({url})" for name, msg, url in evidence[:30]
    ) or "- No recent commit evidence was returned."

    focus = evidence[0][1] if evidence else "the engineering work documented across the repositories"
    repo_links = "\n".join(f"- [{r['name']}]({r['html_url']})" for r in repos) or "- No public repositories found."

    lines += [
        "## Draft content for review",
        "",
        "These are conservative starting drafts. Verify every factual claim and add technical context before approval.",
        "",
        "### LinkedIn",
        f"Recent work across my public repositories has focused on practical engineering: {focus}. I’m documenting the decisions, implementation details, and lessons learned so the work is reviewable and reusable.\n\nWhat reliability or design trade-off would you investigate first?",
        "",
        "### X",
        f"Engineering note: {focus}.\n\nI’m collecting implementation evidence and trade-offs in public, with an emphasis on reliable systems over novelty.",
        "",
        "### Instagram carousel outline",
        "1. The engineering problem\n2. The constraint or failure mode\n3. The approach taken\n4. Evidence from the repository\n5. What remains unresolved",
        "",
        "### DEV / Hashnode article angle",
        f"Working title: “Engineering notes: {focus}”\n\nBuild an article only after adding the problem context, architecture, alternatives considered, test evidence, and limitations. Do not infer these details from commit titles alone.",
        "",
        "### Threads",
        f"Small research update: {focus}. I’m keeping the implementation and evidence public, including what is still uncertain. Reliability is a practice, not a slogan.",
        "",
        "## Public repository inventory",
        repo_links,
        "",
        "## Approval checklist",
        "- [ ] Review the repository evidence and links.",
        "- [ ] Correct or remove any inaccurate claims.",
        "- [ ] Approve LinkedIn draft.",
        "- [ ] Approve X draft.",
        "- [ ] Approve Instagram outline.",
        "- [ ] Approve DEV / Hashnode angle.",
        "- [ ] Approve Threads draft.",
        "",
        "## Publishing safety",
        "**This workflow only creates this review issue. It does not publish, schedule, or send content.** Approval here records editorial review only; it does not trigger publishing. Any future publishing integration must be separately configured and require an explicit approval action.",
        "",
        "---",
        "",
        "## Commit evidence detail",
        evidence_lines,
    ]
    title = f"Weekly research visibility review — {today}"
    body = "\n".join(lines)
    existing = api(f"/repos/{CENTRAL}/issues?state=all&per_page=100")
    if any(i.get("title") == title for i in existing):
        print(f"Review issue already exists: {title}")
        return
    issue = api(f"/repos/{CENTRAL}/issues", method="POST", payload={"title": title, "body": body})
    print(f"Created review issue: {issue.get('html_url')}")

if __name__ == "__main__":
    main()

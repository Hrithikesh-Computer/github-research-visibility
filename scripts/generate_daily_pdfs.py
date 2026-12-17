#!/usr/bin/env python3
"""Create a daily master PDF and five platform-specific draft PDFs. Never publishes."""
import datetime as dt
import html
from pathlib import Path
from zoneinfo import ZoneInfo
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
import generate_visibility_report as source

OUT=Path("dist/reports")
FONT="Helvetica"
BOLD="Helvetica-Bold"
regular="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
bold="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
if Path(regular).exists() and Path(bold).exists():
    pdfmetrics.registerFont(TTFont("DV",regular))
    pdfmetrics.registerFont(TTFont("DV-Bold",bold))
    FONT="DV"; BOLD="DV-Bold"

def esc(value):
    return html.escape(str(value or "")).replace("\n","<br/>")

def style(name, **kwargs):
    return ParagraphStyle(name, **kwargs)

def render(path,title,subtitle,sections):
    story=[Paragraph(esc(title),style("TitleCustom",fontName=BOLD,fontSize=20,leading=25,textColor=colors.HexColor("#172554"),spaceAfter=8)),
           Paragraph(esc(subtitle),style("SubtitleCustom",fontName=FONT,fontSize=8,leading=11,textColor=colors.HexColor("#475569"),spaceAfter=12))]
    for heading,items in sections:
        story.append(Paragraph(esc(heading),style("SectionCustom",fontName=BOLD,fontSize=13,leading=17,textColor=colors.HexColor("#1e3a8a"),spaceBefore=10,spaceAfter=5)))
        for item in items:
            if isinstance(item,tuple) and item[0]=="link":
                story.append(Paragraph('<link href="'+esc(item[2])+'" color="#1d4ed8">'+esc(item[1])+'</link>',style("LinkCustom",fontName=FONT,fontSize=8.5,leading=12,spaceAfter=5)))
            else:
                text=item[1] if isinstance(item,tuple) else item
                story.append(Paragraph(esc(text),style("BodyCustom",fontName=FONT,fontSize=8.5,leading=12,spaceAfter=5)))
    def footer(canvas,doc):
        canvas.saveState(); canvas.setFont("Helvetica",7); canvas.setFillColor(colors.HexColor("#64748b"))
        canvas.drawString(18*mm,10*mm,"GitHub Research Visibility | Draft only — not approved or published")
        canvas.drawRightString(192*mm,10*mm,str(doc.page)); canvas.restoreState()
    doc=SimpleDocTemplate(str(path),pagesize=A4,rightMargin=18*mm,leftMargin=18*mm,topMargin=17*mm,bottomMargin=18*mm,title=title)
    doc.build(story,onFirstPage=footer,onLaterPages=footer)

def main():
    now=dt.datetime.now(ZoneInfo("Asia/Kolkata")); day=now.date().isoformat()
    repos=source.public_repositories()
    evidence=[(r,source.collect_evidence(r)) for r in repos]
    active=sorted([(r,e) for r,e in evidence if e["commits"]],key=lambda pair:(pair[1]["commits"][0].get("research_score",0),pair[1]["commits"][0].get("author_date","")),reverse=True)
    if active and active[0][1]["commits"][0].get("research_score",0)>=3:
        r,e=active[0]; c=e["commits"][0]
        score=c.get("research_score",0)
        focus=f"{r['name']}: {c['message']}"; paths=", ".join(c["files"][:6]) or "not exposed"
        proof=c["url"]
        diff_items=[f"{p['filename']} [{p['status']}]: {p['patch'][:900]}" for p in c.get("patches",[]) if p.get("patch")]
        evidence_items=diff_items[:4] or ["GitHub did not expose a textual patch for this commit. Inspect the source commit directly."]
        repo_context=(e.get("readme") or r.get("description") or "No repository context was available.")[:1000]
        diff_stats=c.get("stats") or {}
    else:
        focus="No recent commit evidence found"; score=0; paths="not available"; proof=""
        evidence_items=["No diff evidence was available in this scan."]
        repo_context="No repository context was available."
        diff_stats={}
    stamp=f"Generated {now.strftime('%d %b %Y, %I:%M %p IST')} | {len(repos)} public repositories scanned"
    link=("link","Open source commit",proof) if proof else "No source commit URL was available."
    platform=[
      ("linkedin","LinkedIn research post","Test Tue–Thu at 4:00 PM IST.",[
        f"Research note: {focus}.",f"Evidence triage score: {score}/8 (heuristic; not a quality or impact score).",f"Repository context: {repo_context}",
        f"The latest visible change touches {paths}. The available diff reports +{diff_stats.get('additions',0)} / -{diff_stats.get('deletions',0)} lines; this describes change size, not impact.",
        "What I am examining: what changed, which contract or behaviour the change affects, and what evidence is needed before drawing conclusions.",
        "The source diff is the starting evidence. The problem statement, motivation, alternatives, and validation must be confirmed by the author before publication.",
        "I avoid treating a commit message, line count, or filename as proof of correctness or production impact.",link,
        "Question for practitioners: what test or invariant would you require before trusting a change like this?"]),
      ("x","X technical thread","Test Tue–Thu at 8:30 PM IST; compare one weekday morning slot.",[
        f"1/ Engineering research note: {focus}.",f"2/ Evidence triage score: {score}/8 (heuristic, not impact). Context: {repo_context}",f"3/ The commit touches {paths}.",
        f"4/ Diff size: +{diff_stats.get('additions',0)} / -{diff_stats.get('deletions',0)} lines. Size is not a quality metric.",
        "5/ The useful questions are: what behaviour changed, what contract must hold, and what regression would matter?",
        "6/ Verify the implementation and tests before claiming a result. A diff alone does not establish correctness.",link]),
      ("instagram","Instagram carousel","Test Thu/Sat at 7:30 PM IST; consult follower active-time insights.",[
        "Slide 1 — Research question: what should a reliable system guarantee?",
        f"Slide 2 — Context: {repo_context}",f"Slide 3 — Observed change: {focus}.",f"Evidence triage: {score}/8 (heuristic, not impact).",
        f"Slide 4 — Source evidence: {paths}.",
        f"Slide 5 — Diff size: +{diff_stats.get('additions',0)} / -{diff_stats.get('deletions',0)} lines; this is change volume, not measured impact.",
        "Slide 6 — What remains to verify: behaviour, edge cases, regression tests, and operational consequences.",
        "Caption: This carousel is based on a public commit. The source does not by itself prove the motivation, correctness, or production outcome.",link]),
      ("dev-hashnode","DEV / Hashnode article","Test Tue/Wed at 4:00 PM IST; prioritize technical completeness.",[
        f"Working title: {focus} — reading an engineering change through its evidence.",f"Evidence triage score: {score}/8 (heuristic only; not a correctness or impact rating).",
        f"Repository context: {repo_context}",f"Observed scope: {paths}. Diff size: +{diff_stats.get('additions',0)} / -{diff_stats.get('deletions',0)} lines.",
        "Article draft: Start with the engineering question and why the property matters. Describe only the behaviour visible in the linked diff, then walk through the relevant files and the contract each change appears to touch.",
        "Next, explain failure modes and alternatives from first-hand design context. Do not invent motivation or claim an alternative was evaluated unless documented.",
        "Validation section: list exact tests, commands, fixtures, or benchmarks actually run. If repository evidence does not show them, say validation is not established by this scan.",
        "Close with limitations, unresolved questions, and links to the source commit. Expand only after author verification.",link]),
      ("threads","Threads research note","Test Thu/Sun at 8:30 PM IST; compare weekday morning activity.",[
        f"Research note: {focus}.",f"Evidence triage score: {score}/8 (heuristic, not impact).",f"The repository context: {repo_context}",
        f"The visible change touches {paths}. That's a useful lead, not a complete explanation.",
        "The questions worth documenting are the intended invariant, edge cases, and regression evidence.",
        "I am keeping the distinction clear between what the public diff shows and what still needs author verification.",link])
    ]
    OUT.mkdir(parents=True,exist_ok=True)
    for slug,title,timing,content in platform:
        render(OUT/f"{day}-{slug}.pdf",title,stamp,[("Suggested timing",[timing,"These are broad benchmark-based starting hypotheses, not guaranteed best times for this account. Test for 4–6 weeks."]),("Draft",content),("Manual review required",[
          "Open source links and confirm the technical interpretation.",
          "Add the real problem, rationale, trade-offs and validation from first-hand knowledge.",
          "Remove confidential, employer, customer and security-sensitive information.",
          "Publish manually only after your own review. This workflow never publishes or schedules."])])
    master=[("Method",[
      "Dynamically discovered public repositories; excluded archived repositories and forks.",\n      "Commit candidates are ranked by a transparent file-type and message-keyword heuristic (0–8); this is triage, not a measure of engineering quality.",\n      "If the strongest candidate scores below 3/8, the platform outputs are explicitly withheld as publishable drafts and become research prompts only.",
      "Read descriptions, language metadata, README context, up to eight recent commits, changed paths, aggregate diff statistics, and available textual patch excerpts.",
      "Public repository reads are unauthenticated. The Actions token is reserved for writing the review issue in this central repository.",
      "This is evidence gathering, not an independent code audit, test run, benchmark, security review or proof of production impact. Private repositories are not scanned."]),
      ("Top research signal",[focus,"Changed paths: "+paths,f"Diff statistics: +{diff_stats.get('additions',0)} / -{diff_stats.get('deletions',0)} lines","Repository context: "+repo_context,link]),
      ("Available source diff excerpts",evidence_items)]
    for repo,ev in evidence:
        master.append((repo["full_name"],[
          repo.get("description") or "No repository description.",
          "Languages: "+(", ".join(ev["languages"]) or "not reported"),
          "README context: "+(ev["readme"] or "No readable README returned."),
          *[f"Commit: {c['message']} ({c['sha']}); files: {', '.join(c['files']) or 'not exposed'}" for c in ev["commits"]],
          *[("link","Open commit",c["url"]) for c in ev["commits"] if c["url"]]]))
    master.append(("Platform PDFs",[f"{title}: {day}-{slug}.pdf" for slug,title,_,_ in platform]))
    master.append(("Publishing safety",["All copy is an editorial starting point. Verify claims, links and confidentiality. No social account is connected; no publishing or scheduling occurs."]))
    render(OUT/f"{day}-master-research-report.pdf","Daily GitHub research visibility report",stamp,master)
    issue_body="\n".join([f"# Daily research visibility report — {day}","",f"Scanned {len(repos)} public, non-archived, non-fork repositories.",f"Primary signal: {focus}.",f"Evidence triage score: {score}/8 (heuristic only).",f"Source commit: {proof or 'not available'}.","","Download the daily-research-visibility-pdfs artifact from this workflow run. It contains the master PDF and five platform-specific PDFs (30-day retention).","","## Approval checklist — manual only","- [ ] Approve LinkedIn draft","- [ ] Approve X thread","- [ ] Approve Instagram carousel","- [ ] Approve DEV / Hashnode article","- [ ] Approve Threads note","- [ ] Confirm source links and claims","- [ ] Confirm no confidential or employer-sensitive information","","Checking a box records your review only. It does not publish or schedule anything. This workflow does not read approval checkboxes or trigger external posting.","","## Timing experiments (IST)","- LinkedIn: Tue–Thu, 4:00 PM","- X: Tue–Thu, 8:30 PM; compare weekday morning","- Instagram: Thu/Sat, 7:30 PM","- DEV / Hashnode: Tue/Wed, 4:00 PM","- Threads: Thu/Sun, 8:30 PM","","These are benchmark hypotheses, not account-specific facts. Test for 4–6 weeks using native analytics. This scan does not run code, tests, benchmarks or independent AI source review.", "Low-evidence guard: if the best candidate scores below 3/8, treat content as a research prompt only; do not publish without adding first-hand engineering context.","","**Manual publishing only. No social account is connected; no publishing or scheduling occurs.**"])
    title=f"Daily research visibility report — {day}"
    existing=source.api(f"/repos/{source.CENTRAL}/issues?state=all&per_page=100") or []
    prior=next((i for i in existing if i.get("title")==title),None)
    if prior:
        issue=source.api(f"/repos/{source.CENTRAL}/issues/{prior['number']}",method="PATCH",payload={"body":issue_body})
    else:
        issue=source.api(f"/repos/{source.CENTRAL}/issues",method="POST",payload={"title":title,"body":issue_body})
    print(f"Daily report issue: {issue.get('html_url')}")
    print(f"Created {len(list(OUT.glob('*.pdf')))} PDFs in {OUT}; scanned {len(repos)} public repositories.")

if __name__=="__main__": main()

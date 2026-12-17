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
    active=[(r,e) for r,e in evidence if e["commits"]]
    if active:
        r,e=active[0]; c=e["commits"][0]
        focus=f"{r['name']}: {c['message']}"; paths=", ".join(c["files"][:6]) or "not exposed"
        proof=c["url"]
    else:
        focus="No recent commit evidence found"; paths="not available"; proof=""
    stamp=f"Generated {now.strftime('%d %b %Y, %I:%M %p IST')} | {len(repos)} public repositories scanned"
    link=("link","Open source commit",proof) if proof else "No source commit URL was available."
    platform=[
      ("linkedin","LinkedIn research post","Test Tue–Thu at 4:00 PM IST.",[
        f"This research note comes from recent public work: {focus}.",
        f"The visible change touches: {paths}.",
        "Add first-hand context: the problem, constraints, alternatives, design rationale and validation actually performed.",
        "Do not imply production impact or test results without evidence.",link,
        "Discussion prompt: What evidence would you want before trusting this design in production?"]),
      ("x","X technical thread","Test Tue–Thu at 8:30 PM IST; compare one weekday morning slot.",[
        f"1/ A small engineering research note: {focus}.",
        f"2/ The visible change touches {paths}.",
        "3/ Explain the problem, constraints, trade-offs and validation. A commit message alone does not establish these.",
        "4/ Keep evidence and unknowns visible; do not overstate outcomes.",link]),
      ("instagram","Instagram carousel","Test Thu/Sat at 7:30 PM IST; consult follower active-time insights.",[
        "Slide 1 — Problem: explain the actual user or system pain.",
        "Slide 2 — Constraint: show the technical constraint and source.",
        f"Slide 3 — Change: {focus}.",
        "Slide 4 — Trade-off: explain an alternative and why it was not selected.",
        "Slide 5 — Evidence: show verified tests or measurements, or explicitly state that validation is not documented.",
        "Caption: add source links and verify every claim. This is a slide outline, not finished artwork.",link]),
      ("dev-hashnode","DEV / Hashnode article","Test Tue/Wed at 4:00 PM IST; prioritize technical completeness.",[
        f"Working title: {focus} — problem, implementation and evidence.",
        "Sections: context and problem; implementation details; design decisions and trade-offs; validation actually performed; limitations and next questions.",
        f"Investigate changed paths: {paths}.",
        "Author must supply rationale, alternatives and first-hand validation. The scan does not run tests or benchmarks.",link]),
      ("threads","Threads research note","Test Thu/Sun at 8:30 PM IST; compare weekday morning activity.",[
        f"Research note from recent public GitHub activity: {focus}.",
        f"The visible change touches {paths}, but the useful explanation is the problem, trade-off and validation behind it.",
        "Keep evidence and unknowns visible rather than overstating what a commit proves.",link])
    ]
    OUT.mkdir(parents=True,exist_ok=True)
    for slug,title,timing,content in platform:
        render(OUT/f"{day}-{slug}.pdf",title,stamp,[("Suggested timing",[timing,"These are broad benchmark-based starting hypotheses, not guaranteed best times for this account. Test for 4–6 weeks."]),("Draft",content),("Manual review required",[
          "Open source links and confirm the technical interpretation.",
          "Add the real problem, rationale, trade-offs and validation from first-hand knowledge.",
          "Remove confidential, employer, customer and security-sensitive information.",
          "Publish manually only after your own review. This workflow never publishes or schedules."])])
    master=[("Method",[
      "Dynamically discovered public repositories; excluded archived repositories and forks.",
      "Read descriptions, language metadata, README context and up to three recent commits with changed paths.",
      "This is evidence gathering, not an independent code audit, test run, benchmark, security review or proof of production impact. Private repositories are not scanned."]),
      ("Top research signal",[focus,"Changed paths: "+paths,link])]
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
    issue_body="\n".join([f"# Daily research visibility report — {day}","",f"Scanned {len(repos)} public, non-archived, non-fork repositories.",f"Primary signal: {focus}.","","Download the daily-research-visibility-pdfs artifact from this workflow run. It contains the master PDF and five platform-specific PDFs (30-day retention).","","## Timing experiments (IST)","- LinkedIn: Tue–Thu, 4:00 PM","- X: Tue–Thu, 8:30 PM; compare weekday morning","- Instagram: Thu/Sat, 7:30 PM","- DEV / Hashnode: Tue/Wed, 4:00 PM","- Threads: Thu/Sun, 8:30 PM","","These are benchmark hypotheses, not account-specific facts. Test for 4–6 weeks using native analytics. This scan does not run code, tests, benchmarks or independent AI source review.","","**Manual publishing only. This workflow does not publish, schedule or connect social accounts.**"])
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

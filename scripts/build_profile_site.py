#!/usr/bin/env python3
"""Build a public personal portfolio from an explicit, source-reviewed profile configuration."""
import argparse
import html
import json
import shutil
from pathlib import Path
from urllib.parse import urlparse

from scripts.build_public_site import approved_assets

PROFILE_CSS = """
:root{font-family:Inter,ui-sans-serif,system-ui,sans-serif;color:#e9eef7;background:#0b1220;line-height:1.65}
*{box-sizing:border-box}body{margin:0}a{color:#8db7ff;text-decoration:none}a:hover{text-decoration:underline}
.wrap{max-width:1080px;margin:auto;padding:0 26px}header{padding:94px 0 76px;background:radial-gradient(ellipse at 80% 10%,#243c61 0,transparent 50%),#111d31;border-bottom:1px solid #26354a}
.eyebrow{font-size:12px;text-transform:uppercase;letter-spacing:.14em;color:#9bb4d5;font-weight:700}
h1{font-size:clamp(42px,7vw,76px);line-height:1.03;letter-spacing:-.045em;max-width:850px;margin:18px 0}
h2{font-size:32px;letter-spacing:-.025em;margin:10px 0 28px}h3{font-size:20px;margin:8px 0}
.intro{font-size:19px;max-width:780px;color:#c5d1e1}.nav{display:flex;gap:22px;flex-wrap:wrap;margin-top:30px}
section{padding:64px 0;border-bottom:1px solid #26354a}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(245px,1fr));gap:16px}
.tile,.project{background:#121e30;border:1px solid #293b53;border-radius:16px;padding:22px}.tile p,.project p{color:#c0ccdc}
.links{display:flex;gap:18px;flex-wrap:wrap}.steps{list-style:none;padding:0;display:grid;gap:16px}
.steps li{display:grid;grid-template-columns:220px 1fr;gap:20px;padding:16px 0;border-bottom:1px solid #26354a}
.steps span,.muted{color:#aab8ca}.disclaimers{color:#aab8ca;padding-left:20px}
footer{padding:36px 0 60px;color:#9aaac0;font-size:14px}
.prose{white-space:pre-wrap;overflow-wrap:anywhere;font:16px/1.85 ui-serif,Georgia,serif;color:#d7e0ed;margin:28px 0}
@media(max-width:620px){header{padding:65px 0 50px}.steps li{grid-template-columns:1fr;gap:4px}h2{font-size:27px}}
"""

def render_page(title, body, description="Evidence-led engineering portfolio"):
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta name="description" content="{html.escape(description, quote=True)}"><title>{html.escape(title)} · Portfolio</title><style>{PROFILE_CSS}</style></head><body>{body}</body></html>')

def safe_url(value):
    parsed = urlparse(str(value or ""))
    return parsed.scheme in ("https", "http") and bool(parsed.netloc)

def load_config(path):
    config = json.loads(Path(path).read_text(encoding="utf-8"))
    if config.get("schema_version") != 1:
        raise ValueError("Unsupported public portfolio config schema")
    for group in ("focus", "projects", "method", "links", "disclaimers"):
        if not isinstance(config.get(group), list):
            raise ValueError(f"Expected {group} to be a list")
    for project in config["projects"]:
        if not safe_url(project.get("url")) or not safe_url(project.get("evidence")):
            raise ValueError(f"Project {project.get('name')} must have valid repository and evidence URLs")
    for link in config["links"]:
        if not safe_url(link.get("url")):
            raise ValueError(f"Invalid external link: {link.get('label')}")
    return config

def build(config_path, state_dir, output_dir):
    config = load_config(config_path)
    assets = approved_assets(state_dir) if state_dir else []
    output = Path(output_dir)
    if output.exists():
        shutil.rmtree(output)
    (output / "articles").mkdir(parents=True)

    def esc(value):
        return html.escape(str(value or ""), quote=True)

    focus = "".join(f'<article class="tile"><h3>{esc(x["title"])}</h3><p>{esc(x["description"])}</p></article>' for x in config["focus"])
    projects = "".join(
        f'<article class="project"><p class="eyebrow">{esc(x["category"])}</p><h3>{esc(x["name"])}</h3>'
        f'<p>{esc(x["description"])}</p><p class="links"><a href="{esc(x["url"])}" target="_blank" rel="noopener noreferrer">Repository ↗</a>'
        f' <a href="{esc(x["evidence"])}" target="_blank" rel="noopener noreferrer">Evidence ↗</a></p></article>'
        for x in config["projects"])
    method = "".join(f'<li><strong>{esc(x["title"])}</strong><span>{esc(x["description"])}</span></li>' for x in config["method"])
    links = "".join(f'<a href="{esc(x["url"])}" target="_blank" rel="noopener noreferrer">{esc(x["label"])} ↗</a>' for x in config["links"])
    disclaimers = "".join(f'<li>{esc(x)}</li>' for x in config["disclaimers"])
    articles = []
    for asset in assets:
        rel = f'articles/{esc(asset["slug"])}.html'
        source_links = "".join(f'<li><a href="{esc(url)}" target="_blank" rel="noopener noreferrer">{esc(url)}</a></li>' for url in asset["sources"])
        article = (f'<main><a href="../index.html">← Portfolio</a><article><p class="eyebrow">Human-approved · {esc(asset["content_type"])}</p>'
                   f'<h1>{esc(asset["title"])}</h1><p class="muted">Approved {esc(asset["approved_at"] or "date not recorded")}</p>'
                   f'<div class="prose">{esc(asset["body"])}</div><h2>Source evidence</h2><ul>{source_links}</ul></article></main>')
        (output / rel).write_text(render_page(asset["title"], article), encoding="utf-8")
        articles.append(f'<article class="project"><p class="eyebrow">{esc(asset["content_type"])}</p><h3><a href="{rel}">{esc(asset["title"])}</a></h3><p class="muted">Approved {esc(asset["approved_at"] or "date not recorded")}</p></article>')
    article_section = (f'<section id="writing"><p class="eyebrow">Evidence-backed writing</p><h2>Published notes</h2><div class="grid">{"".join(articles)}</div></section>'
                       if articles else '<section id="writing"><p class="eyebrow">Writing</p><h2>Technical articles</h2><p>Articles will appear here only after an exact revision has passed human review and approval.</p></section>')
    css = """
    :root{font-family:Inter,ui-sans-serif,system-ui,sans-serif;color:#e9eef7;background:#0b1220;line-height:1.65}
    *{box-sizing:border-box}body{margin:0}a{color:#8db7ff;text-decoration:none}a:hover{text-decoration:underline}
    .wrap{max-width:1080px;margin:auto;padding:0 26px}header{padding:94px 0 76px;background:radial-gradient(ellipse at 80% 10%,#243c61 0,transparent 50%),#111d31;border-bottom:1px solid #26354a}
    .eyebrow{font-size:12px;text-transform:uppercase;letter-spacing:.14em;color:#9bb4d5;font-weight:700}
    h1{font-size:clamp(42px,7vw,76px);line-height:1.03;letter-spacing:-.045em;max-width:850px;margin:18px 0}
    h2{font-size:32px;letter-spacing:-.025em;margin:10px 0 28px}h3{font-size:20px;margin:8px 0}
    .intro{font-size:19px;max-width:780px;color:#c5d1e1}.nav{display:flex;gap:22px;flex-wrap:wrap;margin-top:30px}
    section{padding:64px 0;border-bottom:1px solid #26354a}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(245px,1fr));gap:16px}
    .tile,.project{background:#121e30;border:1px solid #293b53;border-radius:16px;padding:22px}.tile p,.project p{color:#c0ccdc}
    .links{display:flex;gap:18px;flex-wrap:wrap}.steps{list-style:none;padding:0;display:grid;gap:16px}
    .steps li{display:grid;grid-template-columns:220px 1fr;gap:20px;padding:16px 0;border-bottom:1px solid #26354a}
    .steps span,.muted{color:#aab8ca}.disclaimers{color:#aab8ca;padding-left:20px}
    footer{padding:36px 0 60px;color:#9aaac0;font-size:14px}
    @media(max-width:620px){header{padding:65px 0 50px}.steps li{grid-template-columns:1fr;gap:4px}h2{font-size:27px}}
    """
    body = (f'<header><div class="wrap"><p class="eyebrow">{esc(config["eyebrow"])}</p><h1>{esc(config["headline"])}</h1>'
            f'<p class="intro">{esc(config["intro"])}</p><nav class="nav"><a href="#work">Selected work ↓</a><a href="#focus">Research focus ↓</a><a href="#method">How I work ↓</a><a href="#writing">Writing ↓</a></nav></div></header>'
            f'<main class="wrap"><section id="work"><p class="eyebrow">Selected work</p><h2>Projects & research</h2><div class="grid">{projects}</div></section>'
            f'<section id="focus"><p class="eyebrow">Research & engineering focus</p><h2>Questions I investigate</h2><div class="grid">{focus}</div></section>'
            f'<section id="method"><p class="eyebrow">Approach</p><h2>How I work</h2><ol class="steps">{method}</ol></section>{article_section}'
            f'<section><p class="eyebrow">Evidence boundaries</p><h2>What this work does — and does not — claim</h2><ul class="disclaimers">{disclaimers}</ul></section>'
            f'<section><p class="eyebrow">Connect & explore</p><h2>Further reading</h2><nav class="nav">{links}</nav></section></main>'
            f'<footer class="wrap">© {esc(config["name"])} · Built from a reviewed public profile configuration. Draft content and private operational records are excluded.</footer>')
    (output / "index.html").write_text(render_page(config["name"], body, config["intro"]), encoding="utf-8")
    (output / ".nojekyll").write_text("", encoding="utf-8")
    return {"project_count":len(config["projects"]),"published_article_count":len(assets),"output":str(output)}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config",default="config/public_portfolio.json")
    parser.add_argument("--state-dir",default="")
    parser.add_argument("--output-dir",required=True)
    args=parser.parse_args()
    print(json.dumps(build(args.config,args.state_dir or None,args.output_dir),indent=2))

if __name__=="__main__":
    main()

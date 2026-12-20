#!/usr/bin/env python3
"""Build a public personal portfolio from an explicit, source-reviewed profile configuration."""
import argparse
import html
import json
import shutil
import sys
from pathlib import Path
from urllib.parse import urlparse

# Support both `python scripts/build_profile_site.py` and package imports.
REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

from scripts.build_public_site import approved_assets, page
from jsonschema import Draft202012Validator, FormatChecker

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

def load_project_registry(registry_path, relationships_path=None):
    registry = json.loads(Path(registry_path).read_text(encoding="utf-8"))
    schema = json.loads((REPOSITORY_ROOT / "schemas/project-registry.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    errors = list(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(registry))
    if errors:
        first = errors[0]
        raise ValueError(f"Invalid public project registry at {list(first.path)}: {first.message}")
    projects = registry["projects"]
    ids = [project["project_id"] for project in projects]
    if len(ids) != len(set(ids)):
        raise ValueError("Public project registry contains duplicate project identifiers")
    if not relationships_path:
        raise ValueError("A canonical relationship graph is required with the project registry")
    graph = json.loads(Path(relationships_path).read_text(encoding="utf-8"))
    graph_schema = json.loads((REPOSITORY_ROOT / "schemas/project-relationships.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(graph_schema)
    Draft202012Validator(graph_schema, format_checker=FormatChecker()).validate(graph)
    known = set(ids)
    allowed_types = set(graph["relationship_types"])
    relationships = graph["relationships"]
    edge_keys = set()
    for edge in relationships:
        if edge["from"] not in known or edge["to"] not in known:
            raise ValueError(f"Relationship references unknown project: {edge}")
        if edge["from"] == edge["to"]:
            raise ValueError("Self relationships are not allowed")
        if edge["type"] not in allowed_types:
            raise ValueError(f"Unknown relationship type: {edge['type']}")
        key = (edge["from"], edge["to"], edge["type"])
        if key in edge_keys:
            raise ValueError(f"Duplicate relationship: {key}")
        edge_keys.add(key)
    return registry, relationships


def build(config_path, state_dir, output_dir, registry_path=None, relationships_path=None):
    config = load_config(config_path)
    registry = None
    relationships = []
    if not registry_path:
        raise ValueError("Pass --registry; project cards must come from the canonical registry")
    registry, relationships = load_project_registry(registry_path, relationships_path)
    assets = approved_assets(state_dir) if state_dir else []
    output = Path(output_dir)
    if output.exists():
        shutil.rmtree(output)
    (output / "articles").mkdir(parents=True)

    def esc(value):
        return html.escape(str(value or ""), quote=True)

    focus = "".join(f'<article class="tile"><h3>{esc(x["title"])}</h3><p>{esc(x["description"])}</p></article>' for x in config["focus"])
    project_records = registry["projects"]

    def render_project(project):
        limitations = "".join("<li>" + esc(item) + "</li>" for item in project["limitations"])
        searchable = " ".join((project["name"], project["summary"], project["repository"],
                               project["project_kind"], project["status"])).lower()
        return (
            '<article class="project" data-project-card data-search="' + esc(searchable) + '">'
            '<p class="eyebrow">' + esc(project["project_kind"]) + " · " + esc(project["status"]) + "</p>"
            "<h3>" + esc(project["name"]) + "</h3><p>" + esc(project["summary"]) + "</p>"
            '<ul class="disclaimers">' + limitations + "</ul>"
            '<p class="links"><a href="https://github.com/' + esc(project["repository"]) +
            '" target="_blank" rel="noopener noreferrer">Repository ↗</a> '
            '<a href="' + esc(project["evidence_url"]) +
            '" target="_blank" rel="noopener noreferrer">Evidence ↗</a></p></article>'
        )

    projects = "".join(render_project(project) for project in project_records)
    project_names = {project["project_id"]: project["name"] for project in project_records}
    relationship_rows = []
    for edge in relationships:
        source = project_names[edge["from"]]
        target = project_names[edge["to"]]
        relationship_rows.append(
            '<article class="relationship"><p class="eyebrow">' + esc(edge["type"].replace("_", " ")) +
            '</p><h3>' + esc(source) + ' <span aria-hidden="true">→</span> ' + esc(target) +
            '</h3><p>' + esc(edge["reason"]) + '</p></article>'
        )
    relationship_section = (
        '<section id="relationships"><p class="eyebrow">Research connections</p>'
        '<h2>How the projects relate</h2><p class="muted">These are documented research and navigation relationships, not shared runtime dependencies.</p>'
        '<div class="grid">' + "".join(relationship_rows) + '</div></section>'
    )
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
        (output / rel).write_text(page(asset["title"], article), encoding="utf-8")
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
    .tile,.project,.relationship{background:#121e30;border:1px solid #293b53;border-radius:16px;padding:22px}.tile p,.project p,.relationship p{color:#c0ccdc}
    .links{display:flex;gap:18px;flex-wrap:wrap}.steps{list-style:none;padding:0;display:grid;gap:16px}
    .project-tools{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin:0 0 18px}
    .project-tools input{width:min(100%,440px);padding:12px 14px;border-radius:10px;border:1px solid #40536d;background:#0b1220;color:#e9eef7;font:inherit}
    .project-tools input:focus{outline:2px solid #8db7ff;outline-offset:2px}
    .relationship h3 span{color:#8db7ff;padding:0 6px}
    .steps li{display:grid;grid-template-columns:220px 1fr;gap:20px;padding:16px 0;border-bottom:1px solid #26354a}
    .steps span,.muted{color:#aab8ca}.disclaimers{color:#aab8ca;padding-left:20px}
    footer{padding:36px 0 60px;color:#9aaac0;font-size:14px}
    @media(max-width:620px){header{padding:65px 0 50px}.steps li{grid-template-columns:1fr;gap:4px}h2{font-size:27px}}
    """
    search_script = """
    <script>
    (function () {
      var input = document.getElementById("project-search");
      var cards = Array.prototype.slice.call(document.querySelectorAll("[data-project-card]"));
      var status = document.getElementById("project-search-status");
      if (!input || !status) return;
      function filterProjects() {
        var query = input.value.trim().toLowerCase();
        var visible = 0;
        cards.forEach(function (card) {
          var match = !query || card.getAttribute("data-search").indexOf(query) !== -1;
          card.hidden = !match;
          if (match) visible += 1;
        });
        status.textContent = visible + " of " + cards.length + " projects shown";
      }
      input.addEventListener("input", filterProjects);
      filterProjects();
    }());
    </script>
    """
    body = (f'<header><div class="wrap"><p class="eyebrow">{esc(config["eyebrow"])}</p><h1>{esc(config["headline"])}</h1>'
            f'<p class="intro">{esc(config["intro"])}</p><nav class="nav"><a href="#work">Selected work ↓</a><a href="#relationships">Project connections ↓</a><a href="#focus">Research focus ↓</a><a href="#method">How I work ↓</a><a href="#writing">Writing ↓</a></nav></div></header>'
            f'<main class="wrap"><section id="work"><p class="eyebrow">Selected work</p><h2>Projects & research</h2>'
            f'<div class="project-tools"><label for="project-search">Find a project</label><input id="project-search" type="search" placeholder="Search by project, topic, status, or repository" autocomplete="off" aria-controls="project-grid">'
            f'<span id="project-search-status" class="muted" aria-live="polite"></span></div>'
            f'<div class="grid" id="project-grid">{projects}</div></section>{relationship_section}'
            f'<section id="focus"><p class="eyebrow">Research & engineering focus</p><h2>Questions I investigate</h2><div class="grid">{focus}</div></section>'
            f'<section id="method"><p class="eyebrow">Approach</p><h2>How I work</h2><ol class="steps">{method}</ol></section>{article_section}'
            f'<section><p class="eyebrow">Evidence boundaries</p><h2>What this work does — and does not — claim</h2><ul class="disclaimers">{disclaimers}</ul></section>'
            f'<section><p class="eyebrow">Connect & explore</p><h2>Further reading</h2><nav class="nav">{links}</nav></section></main>'
            f'<footer class="wrap">© {esc(config["name"])} · Built from a reviewed public profile configuration. Draft content and private operational records are excluded.</footer>'
            + search_script)
    (output / "index.html").write_text(page(config["name"], body, config["intro"]), encoding="utf-8")
    (output / ".nojekyll").write_text("", encoding="utf-8")
    if registry:
        (output / "project-registry.json").write_text(
            json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        (output / "project-relationships.json").write_text(
            json.dumps({"schema_version": 1, "relationships": relationships}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8"
        )
    return {"project_count":len(project_records),"published_article_count":len(assets),
            "registry_id":registry.get("registry_id") if registry else None,"output":str(output)}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config",default="config/public_portfolio.json")
    parser.add_argument("--state-dir",default="")
    parser.add_argument("--output-dir",required=True)
    parser.add_argument("--registry",default="")
    parser.add_argument("--relationships",default="")
    args=parser.parse_args()
    print(json.dumps(build(args.config,args.state_dir or None,args.output_dir,args.registry or None,args.relationships or None),indent=2))

if __name__=="__main__":
    main()

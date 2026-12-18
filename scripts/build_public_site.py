#!/usr/bin/env python3
"""Build a static public portfolio from exact, human-approved content revisions only."""
import argparse
import datetime as dt
import hashlib
import html
import json
import re
import shutil
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
CSS = """
:root{color-scheme:light;font-family:Inter,ui-sans-serif,system-ui,sans-serif;color:#172033;background:#f5f7fb}
*{box-sizing:border-box}body{margin:0}header{padding:64px max(24px,calc((100vw - 960px)/2));background:#142238;color:#fff}
header p{color:#c4d0df;max-width:680px;line-height:1.7}main{max-width:960px;margin:36px auto;padding:0 24px}
h1{font-size:clamp(32px,5vw,52px);line-height:1.1;margin:0}h2{font-size:22px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px}
article{background:#fff;border:1px solid #e1e7ef;border-radius:14px;padding:22px}
a{color:#245fcb;text-decoration:none}a:hover{text-decoration:underline}
.meta{color:#68758a;font-size:13px}.tag{font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:#53647c}
.content{white-space:pre-wrap;overflow-wrap:anywhere;font:15px/1.8 ui-serif,Georgia,serif;color:#243148}
.sources{border-top:1px solid #e5eaf1;margin-top:28px;padding-top:16px;font-size:13px}
footer{max-width:960px;margin:48px auto;padding:24px;color:#68758a;font-size:12px;border-top:1px solid #e1e7ef}
.back{display:inline-block;margin-bottom:20px}
@media(max-width:600px){header{padding:44px 24px}main{margin:24px auto}}
"""

def read_jsonl(path):
    path = Path(path)
    if not path.exists():
        return []
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Malformed JSONL at {path}:{number}") from exc
        if not isinstance(row, dict):
            raise ValueError(f"Expected an object at {path}:{number}")
        rows.append(row)
    return rows

def safe_slug(value):
    slug = re.sub(r"[^a-z0-9]+", "-", str(value).lower()).strip("-")
    return slug[:64] or "article"

def valid_http_url(value):
    parsed = urlparse(str(value or ""))
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)

def approved_assets(state_dir):
    state = Path(state_dir)
    content_dir = state / "content"
    manifest = read_jsonl(content_dir / "content_assets.jsonl")
    approvals = read_jsonl(content_dir / "content_approvals.jsonl")
    claims = read_jsonl(content_dir / "content_claims.jsonl")
    evidence = read_jsonl(state / "evidence.jsonl")
    evidence_by_id = {row.get("id"): row for row in evidence if row.get("id")}
    approvals_by_key = {}
    for row in approvals:
        key = (row.get("asset_id"), row.get("asset_revision"))
        if key in approvals_by_key:
            raise ValueError(f"Duplicate approval projection for {key[0]} revision")
        approvals_by_key[key] = row
    claims_by_asset = {}
    for row in claims:
        claims_by_asset.setdefault(row.get("asset_id"), []).append(row)

    selected = []
    used_slugs = set()
    for asset in manifest:
        asset_id = asset.get("asset_id")
        revision = asset.get("asset_revision")
        approval = approvals_by_key.get((asset_id, revision))
        if not approval or approval.get("state") != "approved":
            continue
        if sorted(approval.get("evidence_ids", [])) != sorted(asset.get("evidence_ids", [])):
            continue
        rel = Path(str(asset.get("body_file", "")))
        if rel.is_absolute() or len(rel.parts) != 2 or rel.parts[0] != "assets" or rel.suffix != ".md" or ".." in rel.parts:
            continue
        body_path = content_dir / rel
        if not body_path.is_file() or body_path.is_symlink():
            continue
        body = body_path.read_text(encoding="utf-8")
        if hashlib.sha256(body.encode("utf-8")).hexdigest() != asset.get("body_sha256"):
            continue
        asset_claims = claims_by_asset.get(asset_id, [])
        if not asset_claims or set(asset.get("claim_ids", [])) - {x.get("claim_id") for x in asset_claims}:
            continue
        claim_evidence = set()
        source_urls = set()
        claims_valid = True
        for claim in asset_claims:
            if not claim.get("evidence_ids") or not claim.get("statement"):
                claims_valid = False
                break
            for evidence_id in claim["evidence_ids"]:
                evidence_row = evidence_by_id.get(evidence_id)
                if not evidence_row or evidence_id not in asset.get("evidence_ids", []):
                    claims_valid = False
                    break
                source_url = evidence_row.get("source_url")
                if not valid_http_url(source_url):
                    claims_valid = False
                    break
                claim_evidence.add(evidence_id)
                source_urls.add(source_url)
            if not claims_valid:
                break
        if not claims_valid or claim_evidence != set(asset.get("evidence_ids", [])):
            continue
        slug = safe_slug(asset_id)
        if slug in used_slugs:
            slug += "-" + hashlib.sha256(str(revision).encode()).hexdigest()[:8]
        used_slugs.add(slug)
        selected.append({
            "asset_id": asset_id,
            "revision": revision,
            "title": asset.get("title") or "Untitled",
            "content_type": asset.get("content_type") or "article",
            "body": body,
            "approved_at": approval.get("updated_at") or approval.get("created_at") or "",
            "reviewer": approval.get("reviewer") or "",
            "sources": sorted(source_urls),
            "slug": slug,
        })
    selected.sort(key=lambda row: (row["approved_at"], row["title"]), reverse=True)
    return selected

def page(title, body, description="Evidence-led engineering notes"):
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="description" content="{html.escape(description, quote=True)}"><title>{html.escape(title)} · Engineering Notes</title>
<style>{CSS}</style></head><body>{body}</body></html>"""

def build(state_dir, output_dir, profile_title="Engineering Notes", require_content=False):
    assets = approved_assets(state_dir)
    if require_content and not assets:
        raise ValueError("No eligible approved assets; refusing to publish an empty site")
    output = Path(output_dir)
    if output.exists():
        shutil.rmtree(output)
    (output / "articles").mkdir(parents=True)
    cards = []
    for asset in assets:
        article_path = f"articles/{asset['slug']}.html"
        source_links = "".join(
            f'<li><a href="{html.escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">{html.escape(url)}</a></li>'
            for url in asset["sources"]
        )
        article_body = (
            '<main><a class="back" href="../index.html">← All notes</a>'
            f'<article><div class="tag">{html.escape(asset["content_type"])}</div>'
            f'<h1>{html.escape(asset["title"])}</h1>'
            f'<p class="meta">Human-approved revision · {html.escape(asset["approved_at"] or "date not recorded")}</p>'
            f'<div class="content">{html.escape(asset["body"])}</div>'
            f'<section class="sources"><h2>Source evidence</h2><ul>{source_links}</ul></section>'
            '</article></main><footer>Published from a revision-matched human approval record. '
            'This page contains no draft queue or operational state.</footer>'
        )
        (output / article_path).write_text(page(asset["title"], article_body), encoding="utf-8")
        cards.append(
            f'<article><div class="tag">{html.escape(asset["content_type"])}</div>'
            f'<h2><a href="{html.escape(article_path, quote=True)}">{html.escape(asset["title"])}</a></h2>'
            f'<p class="meta">Approved {html.escape(asset["approved_at"] or "date not recorded")}</p>'
            f'<p>{len(asset["sources"])} source references</p></article>'
        )
    cards_html = "".join(cards) or '<article><h2>No approved articles yet</h2><p>Approved work will appear here after an explicit review decision.</p></article>'
    index_body = (
        f'<header><h1>{html.escape(profile_title)}</h1>'
        '<p>Selected engineering work, documented with source evidence. '
        'Only explicitly approved content revisions appear here.</p></header>'
        f'<main><h2>Published notes</h2><div class="grid">{cards_html}</div></main>'
        '<footer>Generated from GitHub-hosted source records. Drafts, pending reviews, '
        'rejected revisions and operational data are excluded.</footer>'
    )
    (output / "index.html").write_text(page(profile_title, index_body), encoding="utf-8")
    (output / ".nojekyll").write_text("", encoding="utf-8")
    manifest = {
        "generated_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "published_asset_count": len(assets),
        "assets": [{"asset_id": x["asset_id"], "revision": x["revision"], "slug": x["slug"]} for x in assets],
    }
    (output / "publication-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--title", default="Engineering Notes")
    parser.add_argument("--require-content", action="store_true", help="Fail closed when no approved assets are eligible.")
    args = parser.parse_args()
    print(json.dumps(build(args.state_dir, args.output_dir, args.title, require_content=args.require_content), indent=2))

if __name__ == "__main__":
    main()

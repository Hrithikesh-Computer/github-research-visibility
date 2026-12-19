#!/usr/bin/env python3
"""Generate deterministic, evidence-linked content drafts. Never publishes."""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ROOT / "schemas"
FORMATS = ("technical_note", "linkedin_post", "x_thread", "instagram_carousel", "dev_article", "threads_post")
ALLOWED_STATUSES = {"observed", "verified", "author_confirmed"}


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def read_jsonl(path):
    path = Path(path)
    if not path.exists():
        return []
    rows = []
    with path.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"Malformed JSONL at {path}:{number}") from exc
            if not isinstance(row, dict):
                raise RuntimeError(f"Expected object at {path}:{number}")
            rows.append(row)
    return rows


def atomic_write(path, payload):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def write_jsonl(path, rows):
    atomic_write(path, b"".join(
        json.dumps(row, sort_keys=True).encode("utf-8") + b"\n" for row in rows
    ))


def stable_id(prefix, *parts):
    value = "|".join(str(part or "") for part in parts)
    return prefix + "-" + hashlib.sha256(value.encode()).hexdigest()[:32]


def sha(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def now_utc():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def parse_time(value):
    try:
        parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(dt.timezone.utc)
    except (TypeError, ValueError):
        return None


def validate(row, name):
    schema = read_json(SCHEMAS / name)
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errors = sorted(validator.iter_errors(row), key=lambda error: list(error.path))
    if errors:
        error = errors[0]
        path = "/".join(str(part) for part in error.path) or "<root>"
        raise ValueError(f"{name} failed at {path}: {error.message}")


def clean(value):
    return re.sub(r"\s+", " ", str(value or "").replace("\r", " ").replace("\n", " ")).strip()



def normalize_title(value):
    """Remove repeated commit subjects without inventing a new headline."""
    title = clean(value).strip(" .:-")
    if not title:
        return "Engineering change"
    while True:
        match = re.fullmatch(r"(.{3,180}?)\s+\1", title, flags=re.IGNORECASE)
        if not match:
            break
        title = match.group(1).strip()
    return title


def changed_paths(change, evidence_by_id):
    """Read file paths from source_ref; excerpts are not a reliable path index."""
    paths = set()
    for evidence_id in change.get("evidence_ids", []):
        record = evidence_by_id.get(evidence_id, {})
        source_ref = str(record.get("source_ref", ""))
        # File evidence uses <commit-sha>:<repository-relative-path>.
        if re.fullmatch(r"[0-9a-f]{7,64}:.+", source_ref, flags=re.IGNORECASE):
            path = source_ref.split(":", 1)[1].strip()
            if path and not path.startswith("event:"):
                paths.add(path)
    return paths


def is_editorially_useful(change, evidence_by_id, policy):
    """Exclude commits whose only changes are repository housekeeping metadata."""
    paths = changed_paths(change, evidence_by_id)
    if not paths:
        return True
    housekeeping = set(policy.get("exclude_housekeeping_paths", [".gitignore", "README.md"]))
    def is_housekeeping(path):
        normalized = path.replace("\\", "/")
        if normalized.startswith("./"):
            normalized = normalized[2:]
        return (normalized in housekeeping or normalized.endswith(".pyc")
                or "/__pycache__/" in "/" + normalized + "/"
                or normalized.startswith("__pycache__/"))
    return not all(is_housekeeping(path) for path in paths)


def make_claims(change, asset_id, evidence_by_id):
    claims = []
    for index, observation in enumerate(change.get("observations", []), 1):
        evidence_ids = sorted(set(observation.get("evidence_ids", [])))
        if not evidence_ids:
            continue
        missing = set(evidence_ids) - set(evidence_by_id)
        if missing:
            raise ValueError(f"Observation references missing evidence: {sorted(missing)}")
        evidence = [evidence_by_id[item] for item in evidence_ids]
        statuses = [item.get("verification_status", "unknown") for item in evidence]
        if any(status not in ALLOWED_STATUSES for status in statuses):
            continue
        urls = sorted({item.get("source_url", "") for item in evidence if item.get("source_url")})
        if not urls or any(urlparse(url).scheme not in ("http", "https") or not urlparse(url).netloc for url in urls):
            raise ValueError("Claim evidence must contain valid HTTP(S) source URLs")
        statement = clean(observation.get("text"))
        if not statement:
            continue
        status = "author_confirmed" if "author_confirmed" in statuses else (
            "verified" if all(value == "verified" for value in statuses) else "observed"
        )
        claim = {
            "schema_version": 1,
            "claim_id": stable_id("claim", asset_id, index, statement, ",".join(evidence_ids)),
            "asset_id": asset_id,
            "statement": statement,
            "claim_status": status,
            "evidence_ids": evidence_ids,
            "source_urls": urls,
        }
        validate(claim, "content_claim.schema.json")
        claims.append(claim)
    return claims


def references(claims):
    rows = []
    seen = set()
    for number, claim in enumerate(claims, 1):
        for evidence_id in claim["evidence_ids"]:
            key = (evidence_id, tuple(claim["source_urls"]))
            if key in seen:
                continue
            seen.add(key)
            rows.append(f"- [E{len(rows)+1}] " + ", ".join(claim["source_urls"]) + f" (evidence: {evidence_id}; claim: C{number})")
    return rows


def technical_note(change, project, title, claims):
    lines = [
        "# " + title, "",
        "> Draft technical note · Project: " + project + " · Repository: " + change["repository"]["full_name"], "",
        "## What the source records", ""
    ]
    lines.extend("- " + claim["statement"] + f" [C{index}]"
                 for index, claim in enumerate(claims, 1))
    validation = change.get("validation", {})
    lines += [
        "", "## Source scope", "",
        "- Repository: " + change["repository"]["full_name"],
        "- Commit: " + change["source"]["commit_sha"],
        "- Source: " + change["source"]["url"],
        "- Automated category: " + str(change.get("category", "unknown")) + " (routing metadata, not impact assessment).",
        "", "## Validation status", "",
        "- Test files observed: " + str(validation.get("tests_observed", "unknown")),
        "- Tests executed: " + str(validation.get("tests_executed", "unknown")),
        "- Tests passed: " + str(validation.get("tests_passed", "unknown")),
        "- Benchmarks executed: " + str(validation.get("benchmarks_executed", "unknown")),
        "",
        "The source bundle does not establish successful tests, benchmark results, deployment, or operational impact unless separately evidenced.",
        "", "## What remains unknown", "",
        "- The motivation and constraints behind the change have not been author-confirmed.",
        "- The source diff does not establish why the design was selected or whether it improved a production system.",
        "- Performance, adoption, and business-outcome claims require separate evidence.",
        "", "## Questions for the author", ""
    ]
    questions = change.get("interpretation", {}).get("open_questions", [])
    lines.extend("- " + clean(item) for item in questions[:10])
    if not questions:
        lines += ["- What problem or constraint motivated this change?",
                  "- What validation was performed, and where is its output?"]
    lines += ["", "## Evidence references", ""] + references(claims) + [""]
    return "\n".join(lines)


def render(kind, change, project, title, claims):
    url = change["source"]["url"]
    repo = change["repository"]["full_name"]
    commit = change["source"]["commit_sha"]
    source_message = normalize_title(change.get("source", {}).get("message") or title)
    claim_lines = ["- " + claim["statement"] + f" [C{index}]"
                   for index, claim in enumerate(claims, 1)]
    caveat = ("The repository record does not establish motivation, successful tests, "
              "production deployment, operational impact, or measurable improvement.")
    evidence_lines = references(claims)
    validation = change.get("validation", {})
    validation_lines = [
        "- Test files observed: " + str(validation.get("tests_observed", "unknown")),
        "- Tests executed: " + str(validation.get("tests_executed", "unknown")),
        "- Tests passed: " + str(validation.get("tests_passed", "unknown")),
        "- Benchmarks executed: " + str(validation.get("benchmarks_executed", "unknown")),
    ]
    if kind == "technical_note":
        return technical_note(change, project, title, claims)
    if kind == "dev_article":
        lines = [
            "# " + title, "",
            "A source-grounded engineering walkthrough of a change recorded in **" + repo + "**.",
            "", "## Change at a glance", "",
            "- Commit: [" + commit[:12] + "](" + url + ")",
            "- Recorded subject: " + source_message,
            "- Project: " + project,
            "", "## What the repository evidence establishes", "",
        ]
        lines.extend(claim_lines)
        lines += [
            "", "## Implementation surface", "",
            "The statements above are limited to the changed paths and commit evidence linked to this draft. "
            "They describe recorded repository facts, not a claim that the change improved a running system.",
            "", "## Validation boundary", "",
        ] + validation_lines + [
            "", caveat, "", "## Questions before this becomes a case study", "",
        ]
        questions = change.get("interpretation", {}).get("open_questions", [])
        lines.extend("- " + clean(item) for item in questions[:8])
        if not questions:
            lines.extend(["- What engineering constraint motivated this change?",
                          "- Which test or deployment run validates the resulting behavior?"])
        lines += ["", "## Evidence", ""] + evidence_lines + ["", "Source commit: " + url, ""]
        return "\n".join(lines)
    if kind == "linkedin_post":
        return "\n".join([
            "A small engineering change is only useful when its evidence is clear.", "",
            "**" + title + "**", "",
            "The repository record for " + repo + " shows:", *claim_lines, "",
            "**What I can say:** these are the changes recorded by GitHub.",
            "**What I cannot claim from this evidence alone:** tests passed, production impact, "
            "performance gains, or a measurable reliability improvement.", "",
            "I would add the design motivation and validation results before presenting this as a full case study.",
            "", "Source: " + url, "", "#SoftwareEngineering #Engineering #BuildInPublic", "",
        ])
    if kind == "x_thread":
        posts = [
            "1/5 " + title + ". A source-backed engineering note from " + repo + ".",
            "2/5 What the repository records: " + (claims[0]["statement"] if claims else "No supported observation."),
            "3/5 More evidence: " + (claims[1]["statement"] if len(claims) > 1 else "No second observation is available."),
            "4/5 Boundary: the available evidence does not prove test success, deployment, or production impact.",
            "5/5 Inspect the commit and its evidence before drawing conclusions: " + url,
        ]
        return "\n\n".join(posts) + "\n"
    if kind == "instagram_carousel":
        slides = [
            ("The change", title),
            ("What the source shows", claims[0]["statement"] if claims else "No supported observation available."),
            ("The implementation record", "\n".join(claim["statement"] for claim in claims[1:3]) or "See the linked commit for the recorded change."),
            ("Evidence boundary", "Repository evidence is not proof of test success or production impact."),
            ("Review the source", repo + "\n" + url),
        ]
        return "\n\n".join(
            "## Slide " + str(index) + ": " + heading + "\n\n" + body
            for index, (heading, body) in enumerate(slides, 1)
        ) + "\n"
    if kind == "threads_post":
        first = claims[0]["statement"] if claims else "No supported observation available."
        second = claims[1]["statement"] if len(claims) > 1 else ""
        detail = "\n" + second if second else ""
        return (title + "\n\nThe source record in " + repo + " shows:\n" + first + detail
                + "\n\nI’m keeping the claim narrow: the commit evidence does not establish test success "
                "or production impact.\nSource: " + url + "\n")
    raise ValueError("Unsupported content format: " + kind)

def build(config_path, repository_path, knowledge_dir, state_dir, output_dir, generated_at=None):
    config = read_json(config_path)
    repo_config = read_json(repository_path)
    if config.get("schema_version") != 1 or repo_config.get("schema_version") != 1:
        raise RuntimeError("Unsupported config schema version")
    policy = config.get("editorial_policy", {})
    if policy.get("only_source_supported_claims") is not True:
        raise RuntimeError("Source-supported claims are mandatory")
    if policy.get("private_sources_allowed") is not False:
        raise RuntimeError("Private-source content generation is forbidden")
    if policy.get("direct_publish") is not False:
        raise RuntimeError("Direct publishing is forbidden")
    selection = config["selection"]
    if selection.get("visibility") != "public":
        raise RuntimeError("Only public repository sources are supported")
    formats = config.get("formats", [])
    if not formats or len(formats) != len(set(formats)) or any(kind not in FORMATS for kind in formats):
        raise ValueError("Formats must be a unique, non-empty list of supported formats")

    generated_at = generated_at or now_utc()
    now = parse_time(generated_at)
    if now is None:
        raise ValueError("generated_at must be ISO-8601")
    state_dir, knowledge_dir, output_dir = map(Path, (state_dir, knowledge_dir, output_dir))
    public_repos = {
        item["full_name"] for item in repo_config.get("repositories", [])
        if item.get("enabled", True) and item.get("visibility", "public") == "public"
    }
    projects = {item["repository"]: item for item in read_jsonl(knowledge_dir / "knowledge_projects.jsonl")
                if item.get("repository")}
    changes = read_jsonl(state_dir / "engineering_changes.jsonl")
    evidence = read_jsonl(state_dir / "evidence.jsonl")
    evidence_by_id = {item["id"]: item for item in evidence if item.get("id")}
    if len(evidence_by_id) != len(evidence):
        raise ValueError("Evidence ledger contains duplicate or missing IDs")

    cutoff = now - dt.timedelta(days=max(0, int(selection.get("lookback_days", 30))))
    allowed_status = set(selection.get("lifecycle_statuses", ["observed", "author_reviewed"]))
    allowed_categories = set(selection.get("categories", []))
    eligible = []
    for change in changes:
        repo = change.get("repository", {})
        if repo.get("full_name") not in public_repos or repo.get("visibility") != "public":
            continue
        if change.get("lifecycle_status") not in allowed_status:
            continue
        if allowed_categories and change.get("category") not in allowed_categories:
            continue
        observed = parse_time(change.get("observed_at"))
        if observed is None or observed < cutoff or observed > now:
            continue
        ids = set(change.get("evidence_ids", []))
        missing = ids - set(evidence_by_id)
        if missing and selection.get("require_complete_evidence_lineage", True):
            raise ValueError(f"Change {change.get('id')} missing evidence: {sorted(missing)}")
        if not ids or missing:
            continue
        if any(evidence_by_id[item].get("verification_status") in ("inferred", "unknown") for item in ids):
            continue
        if not is_editorially_useful(change, evidence_by_id, policy):
            continue
        eligible.append(change)
    eligible.sort(key=lambda item: (item.get("observed_at", ""), item.get("id", "")), reverse=True)
    selected = eligible[:max(0, int(selection.get("max_changes_per_run", 3)))]

    output_dir.mkdir(parents=True, exist_ok=True)
    assets, claims_output = [], []
    for change in selected:
        repo = change["repository"]["full_name"]
        project = projects.get(repo, {}).get("name", repo)
        title = "Engineering change in " + repo
        for evidence_id in change.get("evidence_ids", []):
            excerpt = clean(evidence_by_id[evidence_id].get("excerpt"))
            if excerpt:
                title = normalize_title(excerpt[:110])
                break
        for kind in formats:
            asset_id = stable_id("asset", change["id"], kind)
            claims = []
            for index, observation in enumerate(change.get("observations", []), 1):
                ids = sorted(set(observation.get("evidence_ids", [])))
                if not ids:
                    continue
                if set(ids) - set(evidence_by_id):
                    raise ValueError("Observation evidence is missing from evidence ledger")
                records = [evidence_by_id[item] for item in ids]
                statuses = [item.get("verification_status", "unknown") for item in records]
                if any(status not in ALLOWED_STATUSES for status in statuses):
                    continue
                urls = sorted({item.get("source_url", "") for item in records if item.get("source_url")})
                if not urls:
                    raise ValueError("Claim has no source URL")
                statement = clean(observation.get("text"))
                if not statement:
                    continue
                status = "author_confirmed" if "author_confirmed" in statuses else (
                    "verified" if all(value == "verified" for value in statuses) else "observed"
                )
                claim = {
                    "schema_version": 1,
                    "claim_id": stable_id("claim", asset_id, index, statement, ",".join(ids)),
                    "asset_id": asset_id,
                    "statement": statement,
                    "claim_status": status,
                    "evidence_ids": ids,
                    "source_urls": urls,
                }
                validate(claim, "content_claim.schema.json")
                claims.append(claim)
            if not claims:
                continue
            body = render(kind, change, project, title, claims)
            body_sha = sha(body)
            evidence_ids = sorted({item for claim in claims for item in claim["evidence_ids"]})
            revision = sha(body + "\n" + "\n".join(evidence_ids))
            asset = {
                "schema_version": 1,
                "asset_id": asset_id,
                "content_type": kind,
                "title": title,
                "body_file": "assets/" + asset_id + ".md",
                "body_sha256": body_sha,
                "asset_revision": revision,
                "source_change_ids": [change["id"]],
                "claim_ids": [item["claim_id"] for item in claims],
                "evidence_ids": evidence_ids,
                "status": "draft_requires_review",
                "generated_at": generated_at,
                "generator_version": config.get("generator_version", "evidence_content_v1"),
            }
            validate(asset, "content_asset.schema.json")
            atomic_write(output_dir / asset["body_file"], body.encode("utf-8"))
            assets.append(asset)
            claims_output.extend(claims)

    old_approvals = read_jsonl(output_dir / "content_approvals.jsonl")
    by_current = {item["asset_id"]: item for item in assets}
    approvals, preserved = [], set()
    for old in old_approvals:
        current = by_current.get(old.get("asset_id"))
        if current and old.get("asset_revision") == current["asset_revision"]:
            approvals.append(old)
            preserved.add((old["asset_id"], old["asset_revision"]))
        elif current and old.get("state") != "stale":
            stale = dict(old)
            stale["state"] = "stale"
            stale["updated_at"] = generated_at
            stale["decision_notes"] = (stale.get("decision_notes", "") + " Stale: asset revision changed.").strip()
            validate(stale, "approval_record.schema.json")
            approvals.append(stale)
        else:
            approvals.append(old)
    for asset in assets:
        key = (asset["asset_id"], asset["asset_revision"])
        if key in preserved:
            continue
        approval = {
            "schema_version": 1,
            "id": stable_id("approval", *key),
            "asset_id": asset["asset_id"],
            "asset_revision": asset["asset_revision"],
            "platform": asset["content_type"],
            "evidence_ids": asset["evidence_ids"],
            "state": "draft",
            "created_at": generated_at,
            "updated_at": generated_at,
            "decision_notes": "Generated draft; no human approval has been recorded.",
        }
        validate(approval, "approval_record.schema.json")
        approvals.append(approval)

    write_jsonl(output_dir / "content_assets.jsonl", sorted(assets, key=lambda item: (item["source_change_ids"][0], item["content_type"])))
    write_jsonl(output_dir / "content_claims.jsonl", sorted(claims_output, key=lambda item: item["claim_id"]))
    write_jsonl(output_dir / "content_approvals.jsonl", sorted(approvals, key=lambda item: (item["asset_id"], item["created_at"], item["id"])))
    summary = {
        "schema_version": 1,
        "generator_version": config.get("generator_version", "evidence_content_v1"),
        "generated_at": generated_at,
        "changes_available": len(changes),
        "eligible_changes": len(eligible),
        "selected_changes": len(selected),
        "content_assets": len(assets),
        "claim_records": len(claims_output),
        "approval_records": len(approvals),
        "draft_only": True,
        "direct_publish": False,
        "llm_used": False,
    }
    atomic_write(output_dir / "content_summary.json", (json.dumps(summary, indent=2, sort_keys=True) + "\n").encode())
    return assets, claims_output, approvals, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--content-config", default="config/content.json")
    parser.add_argument("--repository-config", default="config/repositories.json")
    parser.add_argument("--knowledge-dir", default=os.environ.get("KNOWLEDGE_OUTPUT_DIR", "data/ingestion"))
    parser.add_argument("--state-dir", default=os.environ.get("INGESTION_STATE_DIR", "data/ingestion"))
    parser.add_argument("--output-dir", default=os.environ.get("CONTENT_OUTPUT_DIR", "data/ingestion/content"))
    args = parser.parse_args()
    _, _, _, summary = build(args.content_config, args.repository_config, args.knowledge_dir,
                             args.state_dir, args.output_dir)
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

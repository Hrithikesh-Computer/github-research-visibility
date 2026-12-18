#!/usr/bin/env python3
"""Build evidence-linked portfolio drafts from public project and knowledge records.

The script creates review artifacts only. It never writes to the public profile
repository and never publishes or merges generated content.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import tempfile
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schemas"


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def read_jsonl(path):
    path = Path(path)
    if not path.exists():
        return []
    records = []
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"Malformed JSONL at {path}:{line_number}") from exc
            if not isinstance(value, dict):
                raise RuntimeError(f"Expected JSON object at {path}:{line_number}")
            records.append(value)
    return records


def atomic_write(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def validate(record, schema_name):
    schema = read_json(SCHEMA_DIR / schema_name)
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errors = sorted(validator.iter_errors(record), key=lambda item: list(item.path))
    if errors:
        error = errors[0]
        raise ValueError(
            f"{schema_name} validation failed at "
            f"{'/'.join(str(x) for x in error.path) or '<root>'}: {error.message}"
        )


def stable_id(*parts):
    value = "|".join(str(part) for part in parts)
    return "portfolio-" + hashlib.sha256(value.encode("utf-8")).hexdigest()[:32]


def utc_now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def build_portfolio(portfolio_config_path, repository_config_path, knowledge_dir,
                    state_dir, output_dir=None, generated_at=None):
    portfolio_config = read_json(portfolio_config_path)
    repository_config = read_json(repository_config_path)
    if portfolio_config.get("schema_version") != 1:
        raise RuntimeError("Unsupported portfolio config schema_version")
    if repository_config.get("schema_version") != 1:
        raise RuntimeError("Unsupported repository registry schema_version")
    visibility = portfolio_config.get("visibility", {})
    if not visibility.get("allow_public_sources", False):
        raise RuntimeError("Public source inclusion must be explicitly enabled")
    if visibility.get("allow_private_sources", False):
        raise RuntimeError("Private portfolio sources are not supported by this generator")
    if visibility.get("publish_directly", True):
        raise RuntimeError("Direct publishing is forbidden; portfolio generation is draft-only")

    public_repositories = {
        item["full_name"]
        for item in repository_config.get("repositories", [])
        if item.get("enabled", True) and item.get("visibility", "public") == "public"
    }
    knowledge_dir = Path(knowledge_dir)
    state_dir = Path(state_dir)
    output_dir = Path(output_dir) if output_dir else state_dir / "portfolio"

    projects = read_jsonl(knowledge_dir / "knowledge_projects.jsonl")
    topics = read_jsonl(knowledge_dir / "knowledge_topics.jsonl")
    links = read_jsonl(knowledge_dir / "knowledge_links.jsonl")
    milestones = read_jsonl(knowledge_dir / "milestones.jsonl")
    evidence = read_jsonl(state_dir / "evidence.jsonl")
    changes = read_jsonl(state_dir / "engineering_changes.jsonl")

    evidence_ids = {item["id"] for item in evidence if item.get("id")}
    change_ids = {item["id"] for item in changes if item.get("id")}
    project_ids = {item["project_id"] for item in projects}
    topic_ids = {item["topic_id"] for item in topics}
    if len(project_ids) != len(projects) or len(topic_ids) != len(topics):
        raise ValueError("Duplicate project or topic IDs in knowledge snapshots")

    for milestone in milestones:
        if milestone.get("project_id") not in project_ids:
            raise ValueError(f"Milestone references unknown project: {milestone.get('project_id')}")
        missing = set(milestone.get("evidence_ids", [])) - evidence_ids
        if missing:
            raise ValueError(f"Milestone references missing evidence IDs: {sorted(missing)}")

    project_topic_ids = {item["project_id"]: set() for item in projects}
    project_evidence_ids = {item["project_id"]: set() for item in projects}
    project_milestones = {item["project_id"]: [] for item in projects}
    change_by_id = {item.get("id"): item for item in changes if item.get("id")}
    for link in links:
        missing_link_evidence = set(link.get("evidence_ids", [])) - evidence_ids
        if missing_link_evidence:
            raise ValueError(
                f"Knowledge link {link.get('link_id')} references missing evidence IDs: "
                f"{sorted(missing_link_evidence)}"
            )
        if link.get("relation") == "associated_with":
            source_id = link.get("source_id")
            target_id = link.get("target_id")
            if source_id not in project_topic_ids or target_id not in topic_ids:
                raise ValueError(f"Knowledge link {link.get('link_id')} has an unknown project/topic endpoint")
            project_topic_ids[source_id].add(target_id)
            project_evidence_ids[source_id].update(link.get("evidence_ids", []))
        elif link.get("relation") == "supports_topic":
            source_id = link.get("source_id")
            target_id = link.get("target_id")
            if source_id not in change_by_id or target_id not in topic_ids:
                raise ValueError(f"Knowledge link {link.get('link_id')} has an unknown change/topic endpoint")
    for milestone in milestones:
        project_milestones[milestone["project_id"]].append(milestone)
        project_evidence_ids[milestone["project_id"]].update(milestone.get("evidence_ids", []))

    topic_project_ids = {item["topic_id"]: set() for item in topics}
    topic_evidence_ids = {item["topic_id"]: set() for item in topics}
    for link in links:
        if link.get("relation") == "supports_topic":
            topic_id = link.get("target_id")
            if topic_id in topic_project_ids:
                change = change_by_id.get(link.get("source_id"))
                if change:
                    repository = change.get("repository", {}).get("full_name")
                    project = next((p for p in projects if p.get("repository") == repository), None)
                    if project:
                        topic_project_ids[topic_id].add(project["project_id"])
                        topic_evidence_ids[topic_id].update(link.get("evidence_ids", []))

    project_records = []
    profile_projects = []
    profile_milestone_budget = max(0, int(portfolio_config.get("max_milestones_in_profile", 12)))
    for project in sorted(projects, key=lambda item: item["project_id"]):
        repository = project.get("repository")
        if repository not in public_repositories:
            continue
        if project.get("project_kind") not in portfolio_config.get("include_project_kinds", []):
            continue
        related_milestones = sorted(
            project_milestones[project["project_id"]],
            key=lambda item: (item["occurred_at"], item["milestone_id"]),
            reverse=True,
        )
        project_evidence = sorted(project_evidence_ids[project["project_id"]])
        record = {
            "schema_version": 1,
            "project_id": project["project_id"],
            "name": project["name"],
            "repository": repository,
            "description": project.get("description", ""),
            "description_source": "curated_knowledge_map",
            "visibility": "public",
            "research_topic_ids": sorted(project_topic_ids[project["project_id"]]),
            "milestone_ids": [item["milestone_id"] for item in related_milestones],
            "evidence_ids": project_evidence,
            "status": "draft_requires_review",
        }
        validate(record, "portfolio_project.schema.json")
        project_records.append(record)
        displayed_milestones = related_milestones[:profile_milestone_budget]
        profile_milestone_budget -= len(displayed_milestones)
        profile_projects.append((project, displayed_milestones))

    topic_records = []
    for topic in sorted(topics, key=lambda item: item["topic_id"]):
        related_projects = sorted(
            topic_project_ids[topic["topic_id"]] & {item["project_id"] for item in project_records}
        )
        topic_records.append({
            "topic_id": topic["topic_id"],
            "name": topic["name"],
            "related_project_ids": related_projects,
            "evidence_ids": sorted(topic_evidence_ids[topic["topic_id"]]),
        })

    included_milestones = [
        milestone
        for project in project_records
        for milestone in project_milestones[project["project_id"]]
    ]
    included_milestones.sort(
        key=lambda item: (item["occurred_at"], item["milestone_id"]), reverse=True
    )
    included_milestones = included_milestones[:max(
        0, int(portfolio_config.get("max_milestones_in_profile", 12))
    )]
    included_milestone_ids = {item["milestone_id"] for item in included_milestones}
    profile_projects = [
        (
            project,
            [item for item in project_milestones[project["project_id"]]
             if item["milestone_id"] in included_milestone_ids],
        )
        for project, _ in profile_projects
    ]

    generated_at = generated_at or utc_now()
    snapshot = {
        "schema_version": 1,
        "snapshot_id": stable_id(
            generated_at,
            *[item["project_id"] for item in project_records],
            *[item["milestone_id"] for item in included_milestones],
        ),
        "generated_at": generated_at,
        "visibility_policy": "public_sources_only",
        "projects": [
            {
                "project_id": item["project_id"],
                "repository": item["repository"],
                "summary_source": "curated_description",
                "evidence_ids": item["evidence_ids"],
            }
            for item in project_records
        ],
        "research_topics": topic_records,
        "milestones": [
            {
                "milestone_id": item["milestone_id"],
                "project_id": item["project_id"],
                "source_url": item["source_url"],
                "evidence_ids": item["evidence_ids"],
                "occurred_at": item["occurred_at"],
            }
            for item in included_milestones
        ],
        "source_counts": {
            "evidence_records": len(evidence),
            "engineering_changes": len(changes),
            "milestones": len(included_milestones),
        },
        "status": "draft_requires_review",
    }
    validate(snapshot, "portfolio_snapshot.schema.json")

    owner = repository_config["owner"]
    headline = portfolio_config["profile_headline"].strip()
    intro = portfolio_config["intro"].strip()
    readme_lines = [
        f"# {owner}",
        "",
        f"**{headline}**",
        "",
        intro,
        "",
        "> This is a generated portfolio draft. Project descriptions are curated; milestones link to observed source events. Review before using it on the public profile.",
        "",
        "## Engineering projects",
        "",
    ]
    for project, related_milestones in profile_projects:
        url = f"https://github.com/{project['repository']}"
        readme_lines.extend([
            f"### [{project['name']}]({url})",
            "",
            project.get("description", ""),
            "",
        ])
        topic_names = [
            item["name"] for item in topics
            if item["topic_id"] in project_topic_ids[project["project_id"]]
        ]
        if topic_names:
            readme_lines.append("Research areas: " + ", ".join(sorted(topic_names)) + ".")
            readme_lines.append("")
        if related_milestones:
            readme_lines.append("Selected observed milestones:")
            for milestone in sorted(
                related_milestones,
                key=lambda item: (item["occurred_at"], item["milestone_id"]),
                reverse=True,
            )[:3]:
                readme_lines.append(
                    f"- [{milestone['title']}]({milestone['source_url']}) "
                    f"({milestone['occurred_at'][:10]})"
                )
            readme_lines.append("")
        readme_lines.append(
            f"Evidence records associated with this project: {len(project_evidence_ids[project['project_id']])}."
        )
        readme_lines.append("")

    readme_lines.extend(["## Research areas", ""])
    for topic in topic_records:
        if not topic["related_project_ids"]:
            continue
        readme_lines.append(
            f"- **{topic['name']}** — associated with "
            + ", ".join(topic["related_project_ids"])
            + "."
        )
    readme_lines.extend([
        "",
        "## Evidence and methodology",
        "",
        "- Project descriptions come from the curated project map.",
        "- Research-area relationships are rule-based topic matches, not author-confirmed conclusions.",
        "- Milestones link to observed GitHub source events; they do not claim measured impact.",
        "- This draft includes public repositories only.",
        "",
        "<!-- Generated draft ends. Review and edit before copying to the public profile README. -->",
        "",
    ])
    readme = "\n".join(readme_lines)

    output_dir.mkdir(parents=True, exist_ok=True)
    atomic_write(output_dir / "portfolio_snapshot.json", (json.dumps(snapshot, indent=2, sort_keys=True) + "\n").encode())
    atomic_write(output_dir / "project_summaries.jsonl", b"".join(
        json.dumps(item, sort_keys=True).encode() + b"\n" for item in project_records
    ))
    atomic_write(output_dir / "profile_README.generated.md", readme.encode("utf-8"))
    atomic_write(output_dir / "portfolio_summary.json", (
        json.dumps({
            "schema_version": 1,
            "generated_at": generated_at,
            "status": "draft_requires_review",
            "public_repositories_included": len(project_records),
            "research_topics": len(topic_records),
            "milestones_included": len(included_milestones),
            "evidence_records_available": len(evidence),
            "engineering_changes_available": len(changes),
            "direct_publish": False,
        }, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8"))
    return snapshot, readme


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--portfolio-config", default="config/portfolio.json")
    parser.add_argument("--repository-config", default="config/repositories.json")
    parser.add_argument("--knowledge-dir", default=os.environ.get("KNOWLEDGE_OUTPUT_DIR", "data/ingestion"))
    parser.add_argument("--state-dir", default=os.environ.get("INGESTION_STATE_DIR", "data/ingestion"))
    parser.add_argument("--output-dir", default=os.environ.get("PORTFOLIO_OUTPUT_DIR", "data/ingestion/portfolio"))
    args = parser.parse_args()
    snapshot, _ = build_portfolio(
        args.portfolio_config, args.repository_config, args.knowledge_dir,
        args.state_dir, args.output_dir
    )
    print(json.dumps({
        "snapshot_id": snapshot["snapshot_id"],
        "status": snapshot["status"],
        "projects": len(snapshot["projects"]),
        "research_topics": len(snapshot["research_topics"]),
        "milestones": len(snapshot["milestones"]),
        "direct_publish": False,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

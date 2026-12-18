#!/usr/bin/env python3
"""Build deterministic, evidence-linked project and research knowledge snapshots.

This module does not call an LLM. All cross-repository links are explainable
keyword matches against a curated topic map or explicit repository mapping.
Candidates remain proposals until an author reviews them.
"""
import argparse
import hashlib
import json
import os
import re
import tempfile
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlparse

from jsonschema import Draft202012Validator, FormatChecker


SCHEMA_DIR = Path(__file__).resolve().parents[1] / "schemas"
OUTPUT_FILES = {
    "projects": "knowledge_projects.jsonl",
    "topics": "knowledge_topics.jsonl",
    "links": "knowledge_links.jsonl",
    "decisions": "decision_candidates.jsonl",
    "patterns": "pattern_candidates.jsonl",
    "questions": "open_questions.jsonl",
    "milestones": "milestones.jsonl",
}
SCHEMA_FOR_OUTPUT = {
    "projects": "project_record.schema.json",
    "topics": "research_topic.schema.json",
    "links": "knowledge_link.schema.json",
    "decisions": "decision_candidate.schema.json",
    "patterns": "pattern_candidate.schema.json",
    "questions": "open_question.schema.json",
    "milestones": "milestone.schema.json",
}


def stable_id(prefix, *parts):
    seed = "|".join(str(part or "") for part in parts)
    return prefix + "-" + hashlib.sha256(seed.encode("utf-8")).hexdigest()[:32]


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def read_jsonl(path):
    path = Path(path)
    if not path.exists():
        return []
    output = []
    with path.open("r", encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"Malformed JSONL at {path}:{number}") from exc
            if not isinstance(record, dict):
                raise RuntimeError(f"Expected object in {path}:{number}")
            output.append(record)
    return output


def atomic_write_bytes(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def write_json(path, value):
    atomic_write_bytes(path, (json.dumps(value, indent=2, sort_keys=True) + "\n").encode("utf-8"))


def write_jsonl(path, records):
    data = b"".join(
        json.dumps(record, sort_keys=True).encode("utf-8") + b"\n"
        for record in records
    )
    atomic_write_bytes(path, data)


def load_schema(name):
    schema = read_json(SCHEMA_DIR / name)
    Draft202012Validator.check_schema(schema)
    return schema


def validate_record(record, schema_name):
    validator = Draft202012Validator(load_schema(schema_name), format_checker=FormatChecker())
    errors = sorted(validator.iter_errors(record), key=lambda item: list(item.path))
    if errors:
        first = errors[0]
        location = "/".join(str(part) for part in first.path) or "<root>"
        raise ValueError(f"{schema_name} validation failed at {location}: {first.message}")


def normalized_text(value):
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


def extract_observation_text(change):
    values = []
    for item in change.get("observations", []):
        if item.get("text"):
            values.append(item["text"])
    values.append(change.get("interpretation", {}).get("summary", ""))
    values.extend(change.get("classification", {}).get("matched_signals", []))
    return "\n".join(values)


def evidence_text(change, evidence_by_id):
    values = []
    for evidence_id in change.get("evidence_ids", []):
        evidence = evidence_by_id.get(evidence_id)
        if evidence:
            values.append(evidence.get("excerpt", ""))
            values.append(evidence.get("source_ref", ""))
    return "\n".join(values)


def find_topic_matches(text, topic):
    normalized = " " + normalized_text(text) + " "
    matches = []
    for term in topic.get("matching_terms", []):
        needle = " " + normalized_text(term) + " "
        if needle.strip() and needle in normalized:
            matches.append(term)
    return sorted(set(matches), key=lambda value: value.lower())


def load_knowledge_map(config_path):
    config = read_json(config_path)
    if config.get("schema_version") != 1:
        raise RuntimeError("Unsupported knowledge map schema_version")
    projects = config.get("projects", [])
    topics = config.get("research_topics", [])
    project_ids = [item.get("project_id") for item in projects]
    repositories = [item.get("repository") for item in projects]
    topic_ids = [item.get("topic_id") for item in topics]
    if None in project_ids or len(project_ids) != len(set(project_ids)):
        raise ValueError("Project IDs must be present and unique")
    if None in repositories or len(repositories) != len(set(repositories)):
        raise ValueError("Each repository must map to exactly one project")
    if None in topic_ids or len(topic_ids) != len(set(topic_ids)):
        raise ValueError("Research topic IDs must be present and unique")
    return config


def project_records(config):
    records = []
    for item in config["projects"]:
        record = {
            "schema_version": 1,
            "project_id": item["project_id"],
            "name": item["name"],
            "repository": item["repository"],
            "description": item.get("description", ""),
            "project_kind": item.get("project_kind", "engineering"),
            "source": "curated_knowledge_map",
            "record_status": "configured",
        }
        validate_record(record, "project_record.schema.json")
        records.append(record)
    return sorted(records, key=lambda record: record["project_id"])


def topic_records(config):
    records = []
    for item in config["research_topics"]:
        record = {
            "schema_version": 1,
            "topic_id": item["topic_id"],
            "name": item["name"],
            "description": item.get("description", ""),
            "matching_terms": item["matching_terms"],
            "matching_method": "normalized_phrase_match_v1",
            "record_status": "configured",
        }
        validate_record(record, "research_topic.schema.json")
        records.append(record)
    return sorted(records, key=lambda record: record["topic_id"])


def link_record(source_type, source_id, relation, target_type, target_id,
                evidence_ids, derivation, status):
    record = {
        "schema_version": 1,
        "link_id": stable_id(
            "link", source_type, source_id, relation, target_type, target_id,
            ",".join(sorted(evidence_ids))
        ),
        "source_type": source_type,
        "source_id": source_id,
        "relation": relation,
        "target_type": target_type,
        "target_id": target_id,
        "evidence_ids": sorted(set(evidence_ids)),
        "derivation": derivation,
        "status": status,
    }
    validate_record(record, "knowledge_link.schema.json")
    return record


def decision_candidate(project, change, matched_signals):
    source = change.get("source", {})
    evidence_ids = sorted(set(change.get("evidence_ids", [])))
    if not evidence_ids:
        return None
    candidate = {
        "schema_version": 1,
        "candidate_id": stable_id("decision", change["id"]),
        "project_id": project["project_id"],
        "change_id": change["id"],
        "repository": project["repository"],
        "source_url": source["url"],
        "candidate_statement": (
            "This change may contain an architectural decision or boundary change. "
            "The available repository evidence does not by itself establish the rationale, "
            "alternatives considered, or whether the change was intended as a durable decision."
        ),
        "candidate_basis": (
            "architecture_category" if change.get("category") == "architecture"
            else "explicit_decision_signal"
        ),
        "matched_signals": sorted(set(matched_signals)),
        "evidence_ids": evidence_ids,
        "open_questions": [
            "What constraint or problem motivated this design?",
            "Which alternatives were considered, and why were they rejected?",
            "Is this a durable architectural decision that should be documented?",
        ],
        "status": "needs_author_confirmation",
    }
    validate_record(candidate, "decision_candidate.schema.json")
    return candidate


def _source_time(change):
    occurred = change.get("occurred_at")
    if occurred:
        return occurred, "source_event_time"
    author_date = change.get("source", {}).get("author_date")
    if author_date:
        return author_date, "source_author_time"
    return change["observed_at"], "observed_time"


def build_knowledge(config_path, state_dir, output_dir=None):
    config = load_knowledge_map(config_path)
    state_dir = Path(state_dir)
    output_dir = Path(output_dir) if output_dir else state_dir

    project_by_repo = {item["repository"]: item for item in config["projects"]}
    projects = project_records(config)
    topics = topic_records(config)
    changes = read_jsonl(state_dir / "engineering_changes.jsonl")
    evidence = read_jsonl(state_dir / "evidence.jsonl")
    events = read_jsonl(state_dir / "events.jsonl")
    evidence_by_id = {item["id"]: item for item in evidence}

    # Fail closed when a change's repository or evidence lineage is not understood.
    for change in changes:
        repository = change.get("repository", {}).get("full_name")
        if repository not in project_by_repo:
            raise ValueError(f"No project mapping configured for engineering change repository: {repository}")
        missing = set(change.get("evidence_ids", [])) - set(evidence_by_id)
        if missing:
            raise ValueError(
                f"Engineering change {change.get('id')} references missing evidence IDs: "
                + ", ".join(sorted(missing))
            )

    links = []
    decisions = []
    questions_accumulator = {}
    topic_changes = defaultdict(list)
    milestones = []

    for change in sorted(changes, key=lambda item: item.get("id", "")):
        repository = change["repository"]["full_name"]
        project = project_by_repo[repository]
        change_id = change["id"]
        evidence_ids = sorted(set(change.get("evidence_ids", [])))

        links.append(link_record(
            "project", project["project_id"], "contains_change",
            "engineering_change", change_id, evidence_ids,
            "curated_knowledge_map", "configured"
        ))
        for evidence_id in evidence_ids:
            links.append(link_record(
                "engineering_change", change_id, "supported_by",
                "evidence_record", evidence_id, [evidence_id],
                "source_event", "observed"
            ))

        context = "\n".join((
            extract_observation_text(change),
            evidence_text(change, evidence_by_id),
            change.get("category", ""),
        ))
        topic_matches = []
        for topic in topics:
            matched_terms = find_topic_matches(context, topic)
            if not matched_terms:
                continue
            topic_matches.append(topic)
            topic_changes[topic["topic_id"]].append({
                "change_id": change_id,
                "project_id": project["project_id"],
                "repository": repository,
                "evidence_ids": evidence_ids,
                "matched_terms": matched_terms,
            })
            links.append(link_record(
                "engineering_change", change_id, "supports_topic",
                "research_topic", topic["topic_id"], evidence_ids,
                "rule_based_v1", "inferred"
            ))
            links.append(link_record(
                "project", project["project_id"], "associated_with",
                "research_topic", topic["topic_id"], evidence_ids,
                "rule_based_v1", "inferred"
            ))

        decision_signals = []
        normalized_context = normalized_text(context)
        for term in ("decision", "adr", "architecture", "architectural", "design", "contract", "interface", "invariant", "state machine"):
            if " " + normalized_text(term) + " " in " " + normalized_context + " ":
                decision_signals.append(term)
        is_candidate = (
            change.get("category") in config.get("rules", {}).get("decision_candidate_categories", ["architecture"])
            or bool(decision_signals)
        )
        if is_candidate:
            candidate = decision_candidate(project, change, decision_signals or ["architecture_category"])
            decisions.append(candidate)
            links.append(link_record(
                "engineering_change", change_id, "supports_candidate",
                "decision_candidate", candidate["candidate_id"], evidence_ids,
                "rule_based_v1", "inferred"
            ))

        for question in change.get("interpretation", {}).get("open_questions", [])[
            :int(config.get("rules", {}).get("max_open_questions_per_change", 20))
        ]:
            question_key = (project["project_id"], normalized_text(question))
            current = questions_accumulator.setdefault(question_key, {
                "project_id": project["project_id"],
                "question": question.strip(),
                "change_ids": set(),
                "evidence_ids": set(),
            })
            current["change_ids"].add(change_id)
            current["evidence_ids"].update(evidence_ids)

        occurred_at, time_basis = _source_time(change)
        milestone = {
            "schema_version": 1,
            "milestone_id": stable_id("milestone", "change", change_id),
            "project_id": project["project_id"],
            "repository": repository,
            "milestone_type": "engineering_change",
            "title": next(
                (item["text"] for item in change.get("observations", []) if item.get("text")),
                "Engineering change observed",
            )[:240],
            "occurred_at": occurred_at,
            "time_basis": time_basis,
            "source_url": change["source"]["url"],
            "evidence_ids": evidence_ids,
            "status": "observed",
        }
        validate_record(milestone, "milestone.schema.json")
        milestones.append(milestone)

    questions = []
    for (project_id, _), item in sorted(questions_accumulator.items()):
        record = {
            "schema_version": 1,
            "question_id": stable_id(
                "question", project_id, normalized_text(item["question"])
            ),
            "project_id": project_id,
            "question": item["question"],
            "change_ids": sorted(item["change_ids"]),
            "evidence_ids": sorted(item["evidence_ids"]),
            "status": "open",
        }
        if not record["evidence_ids"]:
            continue
        validate_record(record, "open_question.schema.json")
        questions.append(record)

    minimum_changes = int(config.get("rules", {}).get("pattern_minimum_distinct_changes", 2))
    minimum_repositories = int(config.get("rules", {}).get("pattern_minimum_distinct_repositories", 2))
    patterns = []
    for topic_id, occurrences in sorted(topic_changes.items()):
        unique_changes = {item["change_id"] for item in occurrences}
        unique_repositories = {item["repository"] for item in occurrences}
        if len(unique_changes) < minimum_changes or len(unique_repositories) < minimum_repositories:
            continue
        topic = next(item for item in topics if item["topic_id"] == topic_id)
        evidence_ids = sorted({eid for item in occurrences for eid in item["evidence_ids"]})
        record = {
            "schema_version": 1,
            "candidate_id": stable_id("pattern", topic_id, *sorted(unique_changes)),
            "topic_id": topic_id,
            "topic_name": topic["name"],
            "change_ids": sorted(unique_changes),
            "repositories": sorted(unique_repositories),
            "distinct_change_count": len(unique_changes),
            "distinct_repository_count": len(unique_repositories),
            "evidence_ids": evidence_ids,
            "summary": (
                f"The configured topic '{topic['name']}' matched {len(unique_changes)} "
                f"distinct engineering changes across {len(unique_repositories)} repositories. "
                "This is a cross-repository recurrence candidate, not proof that the same "
                "design pattern, cause, or implementation is present in each repository."
            ),
            "status": "candidate_requires_review",
        }
        validate_record(record, "pattern_candidate.schema.json")
        patterns.append(record)
        for change_id in sorted(unique_changes):
            change_evidence = next(item["evidence_ids"] for item in occurrences if item["change_id"] == change_id)
            links.append(link_record(
                "research_topic", topic_id, "supports_candidate",
                "pattern_candidate", record["candidate_id"], change_evidence,
                "rule_based_v1", "inferred"
            ))

    # Releases and merged pull requests are timeline observations, not claims of impact.
    for event in events:
        repository = event.get("repository")
        project = project_by_repo.get(repository)
        if not project:
            continue
        evidence_id = stable_id("evidence", event.get("event_id"), "event")
        if evidence_id not in evidence_by_id:
            continue
        event_type = event.get("event_type")
        if event_type == "release":
            milestone_type = "release_observed"
            occurred_at = event.get("occurred_at") or event.get("observed_at")
            time_basis = "release_published_time"
            title = "Release observed: " + (event.get("title") or event.get("source_id", "unknown"))
        elif event_type == "pull_request" and (event.get("attributes") or {}).get("merged_at"):
            milestone_type = "pull_request_merged"
            occurred_at = event["attributes"]["merged_at"]
            time_basis = "pull_request_merged_time"
            title = "Pull request merged: " + (event.get("title") or event.get("source_id", "unknown"))
        else:
            continue
        parsed = urlparse(event.get("source_url", ""))
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            continue
        record = {
            "schema_version": 1,
            "milestone_id": stable_id("milestone", event_type, event.get("event_id")),
            "project_id": project["project_id"],
            "repository": repository,
            "milestone_type": milestone_type,
            "title": title[:240],
            "occurred_at": occurred_at,
            "time_basis": time_basis,
            "source_url": event["source_url"],
            "evidence_ids": [evidence_id],
            "status": "observed",
        }
        validate_record(record, "milestone.schema.json")
        milestones.append(record)

    output = {
        "projects": projects,
        "topics": topics,
        "links": sorted(links, key=lambda item: item["link_id"]),
        "decisions": sorted(decisions, key=lambda item: item["candidate_id"]),
        "patterns": sorted(patterns, key=lambda item: item["candidate_id"]),
        "questions": sorted(questions, key=lambda item: item["question_id"]),
        "milestones": sorted(milestones, key=lambda item: (item["occurred_at"], item["milestone_id"])),
    }
    for key, records in output.items():
        schema_name = SCHEMA_FOR_OUTPUT[key]
        for record in records:
            validate_record(record, schema_name)

    output_dir.mkdir(parents=True, exist_ok=True)
    for key, filename in OUTPUT_FILES.items():
        write_jsonl(output_dir / filename, output[key])

    summary = {
        "schema_version": 1,
        "algorithm_version": "knowledge_map_v1",
        "source_counts": {
            "engineering_changes": len(changes),
            "evidence_records": len(evidence),
            "source_events": len(events),
        },
        "output_counts": {
            "projects": len(projects),
            "research_topics": len(topics),
            "knowledge_links": len(output["links"]),
            "decision_candidates": len(output["decisions"]),
            "pattern_candidates": len(output["patterns"]),
            "open_questions": len(output["questions"]),
            "milestones": len(output["milestones"]),
        },
        "limits": {
            "llm_used": False,
            "heuristic_matches_are_inferences": True,
            "automatic_approval": False,
            "automatic_publishing": False,
        },
    }
    write_json(output_dir / "knowledge_summary.json", summary)
    return output, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config/knowledge_map.json")
    parser.add_argument("--state-dir", default=os.environ.get("INGESTION_STATE_DIR", "data/ingestion"))
    parser.add_argument("--output-dir", default=os.environ.get("KNOWLEDGE_OUTPUT_DIR"))
    args = parser.parse_args()
    _, summary = build_knowledge(args.config, args.state_dir, args.output_dir)
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

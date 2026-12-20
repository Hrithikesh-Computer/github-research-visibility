#!/usr/bin/env python3
"""Validate the curated public project registry and its relationship graph."""
from __future__ import annotations
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "config/project_registry.json"
RELATIONSHIPS = ROOT / "config/project_relationships.json"
REPOSITORIES = ROOT / "config/repositories.json"

def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))

def main() -> int:
    registry, graph, ingestion = load(REGISTRY), load(RELATIONSHIPS), load(REPOSITORIES)
    projects = registry.get("projects", [])
    ids = [p.get("project_id") for p in projects]
    if len(ids) != len(set(ids)):
        raise SystemExit("duplicate project_id")
    known = set(ids)
    for project in projects:
        pid = project.get("project_id", "")
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", pid):
            raise SystemExit(f"invalid project_id: {pid!r}")
        if project.get("visibility") != "public":
            raise SystemExit(f"non-public project in public registry: {pid}")
        if not project.get("limitations"):
            raise SystemExit(f"missing limitations: {pid}")
        if not re.fullmatch(r"[^/]+/[^/]+", project.get("repository", "")):
            raise SystemExit(f"invalid repository coordinate: {pid}")
    allowed = {r["full_name"] for r in ingestion.get("repositories", []) if r.get("enabled")}
    for project in projects:
        # A curated public project may intentionally be excluded from event polling.
        if project["repository"].startswith("Hrithikesh-Computer/") and project["repository"] not in allowed:
            print(f"INFO: curated project not event-ingested: {project['repository']}")
    edge_keys = set()
    for edge in graph.get("relationships", []):
        if edge.get("from") not in known or edge.get("to") not in known:
            raise SystemExit(f"relationship references unknown project: {edge}")
        if edge.get("from") == edge.get("to"):
            raise SystemExit(f"self relationship is not allowed: {edge}")
        key = (edge["from"], edge["to"], edge.get("type"))
        if key in edge_keys:
            raise SystemExit(f"duplicate relationship: {key}")
        edge_keys.add(key)
    if ingestion.get("private_repository_ingestion", {}).get("enabled") is not False:
        raise SystemExit("private repository ingestion must remain disabled")
    if registry.get("visibility_policy", {}).get("private_source_ingestion_enabled") is not False:
        raise SystemExit("public registry must not enable private ingestion")
    print(f"Validated {len(projects)} public projects and {len(edge_keys)} relationships.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

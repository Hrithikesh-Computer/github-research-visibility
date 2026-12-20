#!/usr/bin/env python3
"""Validate the curated public project registry and its relationship graph."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "config/project_registry.json"
RELATIONSHIPS = ROOT / "config/project_relationships.json"
REPOSITORIES = ROOT / "config/repositories.json"
EXPECTED_FIELDS = {
    "project_id", "name", "repository", "visibility", "project_kind",
    "status", "summary", "evidence_url", "limitations",
}
GITHUB_API = "https://api.github.com/repos/"


def load(path: Path):
    """Load a UTF-8 JSON document."""
    return json.loads(path.read_text(encoding="utf-8"))


def validate_registry_records(registry: dict) -> list[dict]:
    """Validate required metadata and evidence URL ownership before API calls."""
    if registry.get("schema_version") != 1:
        raise ValueError("unsupported public registry schema_version")
    owner = registry.get("owner")
    if not isinstance(owner, str) or not re.fullmatch(r"[A-Za-z0-9-]+", owner):
        raise ValueError("registry owner is missing or invalid")
    policy = registry.get("visibility_policy", {})
    if policy.get("public_registry_contains_only_public_repositories") is not True:
        raise ValueError("public-only registry policy must be true")
    if policy.get("private_source_ingestion_enabled") is not False:
        raise ValueError("private source ingestion must remain disabled")
    if policy.get("private_code_or_operational_data_must_never_be_exported") is not True:
        raise ValueError("private code and operational data export must be prohibited")

    contract = registry.get("metadata_contract", {})
    if set(contract.get("required_fields", [])) != EXPECTED_FIELDS:
        raise ValueError("metadata_contract.required_fields does not match project records")
    if contract.get("status_is_not_evidence_level") is not True:
        raise ValueError("status must remain distinct from evidence level")
    if contract.get("limitations_required") is not True:
        raise ValueError("project limitations must be required")

    projects = registry.get("projects")
    if not isinstance(projects, list) or not projects:
        raise ValueError("public project registry must contain projects")

    ids: set[str] = set()
    repositories: set[str] = set()
    for project in projects:
        if not isinstance(project, dict) or not EXPECTED_FIELDS.issubset(project):
            raise ValueError("project record is missing required metadata")
        project_id = project["project_id"]
        repository = project["repository"]
        if not isinstance(project_id, str) or not re.fullmatch(
            r"[a-z0-9]+(?:-[a-z0-9]+)*", project_id
        ):
            raise ValueError(f"invalid project_id: {project_id!r}")
        if project_id in ids:
            raise ValueError(f"duplicate project_id: {project_id}")
        ids.add(project_id)
        expected_prefix = owner + "/"
        if not isinstance(repository, str) or not repository.startswith(expected_prefix):
            raise ValueError(f"repository must belong to registry owner: {repository!r}")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
            raise ValueError(f"invalid repository coordinate: {repository!r}")
        repository_key = repository.casefold()
        if repository_key in repositories:
            raise ValueError(f"duplicate repository: {repository}")
        repositories.add(repository_key)
        for field in ("name", "project_kind", "status", "summary"):
            if not isinstance(project[field], str) or not project[field].strip():
                raise ValueError(f"{project_id}: {field} must be a non-empty string")
        if project["visibility"] != "public":
            raise ValueError(f"non-public project in public registry: {project_id}")
        limitations = project["limitations"]
        if (
            not isinstance(limitations, list)
            or not limitations
            or not all(isinstance(item, str) and item.strip() for item in limitations)
        ):
            raise ValueError(f"{project_id}: limitations must be non-empty strings")
        evidence_url = project["evidence_url"]
        parsed = urlparse(evidence_url if isinstance(evidence_url, str) else "")
        expected_path = "/" + repository
        if (
            parsed.scheme != "https"
            or parsed.netloc != "github.com"
            or not (
                parsed.path == expected_path
                or parsed.path.startswith(expected_path + "/")
            )
        ):
            raise ValueError(f"{project_id}: evidence_url must point into {repository}")
    return projects


def verify_repository_is_public(repository: str, token: str | None = None) -> None:
    """Fail closed unless GitHub confirms the exact repository is public."""
    request = Request(
        GITHUB_API + repository,
        headers={
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            **({"Authorization": f"Bearer {token}"} if token else {}),
        },
    )
    try:
        with urlopen(request, timeout=15) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError) as exc:
        raise RuntimeError(
            f"could not verify public visibility for {repository}: {exc}"
        ) from exc
    if payload.get("full_name", "").casefold() != repository.casefold():
        raise RuntimeError(f"GitHub returned a different repository for {repository}")
    if payload.get("private") is not False or payload.get("visibility") != "public":
        raise RuntimeError(f"GitHub does not confirm {repository} is public")



def verify_evidence_target(evidence_url: str, repository: str, token: str | None = None) -> None:
    """Fail closed unless an evidence URL resolves inside its declared repository."""
    parsed = urlparse(evidence_url)
    segments = [part for part in parsed.path.split("/") if part]
    if len(segments) == 2:
        if "/".join(segments).casefold() != repository.casefold():
            raise RuntimeError(f"evidence URL does not identify {repository}")
        return
    if (
        len(segments) < 5
        or "/".join(segments[:2]).casefold() != repository.casefold()
        or segments[2] not in {"blob", "tree"}
    ):
        raise RuntimeError(f"unsupported evidence URL target: {evidence_url}")

    ref = segments[3]
    path = "/".join(segments[4:])
    if not path:
        raise RuntimeError(f"evidence URL has no target path: {evidence_url}")
    api_url = (
        GITHUB_API + repository + "/contents/" + quote(path, safe="/")
        + "?ref=" + quote(ref, safe="")
    )
    request = Request(
        api_url,
        headers={
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            **({"Authorization": f"Bearer {token}"} if token else {}),
        },
    )
    try:
        with urlopen(request, timeout=15) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError(
            f"evidence target does not resolve for {repository}: {evidence_url}: {exc}"
        ) from exc
    if payload.get("path") != path or payload.get("type") not in {"file", "dir"}:
        raise RuntimeError(f"GitHub returned an unexpected evidence target: {evidence_url}")


def validate_relationships(graph: dict, project_ids: set[str]) -> int:
    """Validate typed project relationships and return their count."""
    allowed_types = set(graph.get("relationship_types", []))
    if not allowed_types:
        raise ValueError("relationship_types must be a non-empty list")
    edge_keys = set()
    for edge in graph.get("relationships", []):
        if edge.get("type") not in allowed_types:
            raise ValueError(f"unknown relationship type: {edge.get('type')!r}")
        if not isinstance(edge.get("reason"), str) or not edge["reason"].strip():
            raise ValueError(f"relationship must include a reason: {edge}")
        if edge.get("from") not in project_ids or edge.get("to") not in project_ids:
            raise ValueError(f"relationship references unknown project: {edge}")
        if edge["from"] == edge["to"]:
            raise ValueError(f"self relationship is not allowed: {edge}")
        key = (edge["from"], edge["to"], edge["type"])
        if key in edge_keys:
            raise ValueError(f"duplicate relationship: {key}")
        edge_keys.add(key)
    return len(edge_keys)


def main() -> int:
    """Validate registry contracts, repository visibility, and relationship graph."""
    registry = load(REGISTRY)
    graph = load(RELATIONSHIPS)
    ingestion = load(REPOSITORIES)
    projects = validate_registry_records(registry)
    if ingestion.get("private_repository_ingestion", {}).get("enabled") is not False:
        raise ValueError("private repository ingestion must remain disabled")
    for item in ingestion.get("repositories", []):
        if item.get("visibility") != "public":
            raise ValueError("only public repositories may appear in the ingestion allowlist")
        if not item.get("full_name", "").startswith(registry["owner"] + "/"):
            raise ValueError("ingestion allowlist contains a repository outside the owner")
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    for project in projects:
        verify_repository_is_public(project["repository"], token)
        verify_evidence_target(project["evidence_url"], project["repository"], token)
        print(f"Verified public repository and evidence target: {project['repository']}")
    edge_count = validate_relationships(
        graph, {project["project_id"] for project in projects}
    )
    print(f"Validated {len(projects)} public projects and {edge_count} relationships.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

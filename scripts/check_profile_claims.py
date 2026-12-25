#!/usr/bin/env python3
"""Validate public profile claims against the curated registry and source paths."""
from __future__ import annotations

import argparse
import json
import os
import re
import time
from pathlib import Path, PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_PATH = ROOT / "config/project_registry.json"
CLAIMS_PATH = ROOT / "config/profile_claims.json"
GITHUB_API = "https://api.github.com/repos/"
ALLOWED_MATURITY = {
    "conceptual", "local_reference", "tested_reference", "workflow_reference",
    "environment_validated", "operational", "production_validated",
}
REQUIRED_FIELDS = {"id", "claim", "repository", "evidence", "maturity", "limitation"}


def load_json(path: Path) -> dict:
    """Load a UTF-8 JSON document."""
    return json.loads(path.read_text(encoding="utf-8"))


def validate_profile_claims(registry: dict, document: dict) -> list[dict]:
    """Validate claim metadata, public registry membership, and safe evidence paths."""
    if document.get("schema_version") != 1:
        raise ValueError("unsupported profile claims schema_version")
    projects = registry.get("projects")
    if not isinstance(projects, list):
        raise ValueError("public project registry must contain a projects list")
    public_projects = {
        item.get("repository"): item
        for item in projects
        if isinstance(item, dict) and item.get("visibility") == "public"
    }
    claims = document.get("claims")
    if not isinstance(claims, list) or not claims:
        raise ValueError("profile claims must be a non-empty list")

    seen: set[str] = set()
    for item in claims:
        if not isinstance(item, dict) or not REQUIRED_FIELDS.issubset(item):
            raise ValueError("claim record is missing required fields")
        claim_id = item["id"]
        if not isinstance(claim_id, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", claim_id):
            raise ValueError(f"invalid claim id: {claim_id!r}")
        if claim_id in seen:
            raise ValueError(f"duplicate claim id: {claim_id}")
        seen.add(claim_id)

        for field in ("claim", "repository", "limitation"):
            if not isinstance(item[field], str) or not item[field].strip():
                raise ValueError(f"{claim_id}: {field} must be a non-empty string")
        repository = item["repository"]
        if repository not in public_projects:
            raise ValueError(f"{claim_id}: repository is not present as public in project_registry.json")
        if item["maturity"] not in ALLOWED_MATURITY:
            raise ValueError(f"{claim_id}: unsupported maturity {item['maturity']!r}")

        evidence = item["evidence"]
        if not isinstance(evidence, list) or not evidence:
            raise ValueError(f"{claim_id}: evidence must be a non-empty list")
        if len(evidence) != len(set(evidence)):
            raise ValueError(f"{claim_id}: duplicate evidence path")
        for path in evidence:
            if not isinstance(path, str) or not path.strip():
                raise ValueError(f"{claim_id}: evidence paths must be non-empty strings")
            parsed = PurePosixPath(path)
            if parsed.is_absolute() or ".." in parsed.parts or "\\" in path or path.startswith("/"):
                raise ValueError(f"{claim_id}: unsafe evidence path {path!r}")
    return claims


def verify_remote_evidence(repository: str, path: str, token: str | None = None) -> None:
    """Fail closed unless GitHub confirms an evidence file on the repository main branch."""
    url = GITHUB_API + repository + "/contents/" + quote(path, safe="/") + "?ref=main"
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    last_error: Exception | None = None
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers=headers), timeout=12) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if payload.get("path") != path or payload.get("type") != "file":
                raise RuntimeError(f"GitHub returned an unexpected evidence target: {repository}/{path}")
            return
        except HTTPError as exc:
            if exc.code not in {408, 425, 429, 500, 502, 503, 504}:
                raise RuntimeError(f"evidence path does not resolve: {repository}/{path}: {exc}") from exc
            last_error = exc
        except (URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_error = exc
        if attempt < 2:
            time.sleep(2 ** attempt)
    raise RuntimeError(f"could not verify evidence path {repository}/{path}: {last_error}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-remote", action="store_true",
                        help="verify each evidence file exists on the repository main branch")
    args = parser.parse_args()
    claims = validate_profile_claims(load_json(REGISTRY_PATH), load_json(CLAIMS_PATH))
    print(f"Validated {len(claims)} profile claim records against the public registry.")
    if args.verify_remote:
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        for item in claims:
            for path in item["evidence"]:
                verify_remote_evidence(item["repository"], path, token)
        print("Verified every declared evidence path against its public repository.")
    else:
        print("Remote evidence-path verification was not requested.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

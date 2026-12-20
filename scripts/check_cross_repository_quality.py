#!/usr/bin/env python3
"""Cross-repository integrity checks for the curated public engineering ecosystem.

This gate reads only repositories declared public in project_registry.json.
It never discovers, lists, or reads private repositories.
"""
from __future__ import annotations

import base64
import json
import os
import re
import sys
from pathlib import PurePosixPath
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen

OWNER = "Hrithikesh-Computer"
API = "https://api.github.com"
PROFILE_REPO = f"{OWNER}/{OWNER}"
PORTFOLIO_URL = "https://my-portfolio-a9ec7.web.app/"
TOKEN = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
MARKDOWN_LINK = re.compile(r"!?(?:\[[^\]]*\])\(([^)]+)\)")
BADGE_WORKFLOW = re.compile(r"/actions/workflows/([^/?#]+\.ya?ml)/badge\.svg")
SKIP_WORDS = {"and", "for", "the", "with", "through", "from", "into", "systems", "research"}


def request_json(url: str):
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}),
    }
    request = Request(url, headers=headers)
    with urlopen(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def request_text(url: str) -> str:
    request = Request(url, headers={"User-Agent": "public-ecosystem-quality-gate"})
    with urlopen(request, timeout=20) as response:
        return response.read().decode("utf-8")


def api_path(repository: str, path: str = "", ref: str | None = None) -> str:
    url = f"{API}/repos/{repository}/contents"
    if path:
        url += "/" + quote(path, safe="/")
    if ref:
        url += "?ref=" + quote(ref, safe="")
    return url


def read_repo_file(repository: str, path: str, ref: str = "main") -> str:
    payload = request_json(api_path(repository, path, ref))
    if payload.get("type") != "file" or "content" not in payload:
        raise ValueError(f"{repository}: expected file at {path}")
    return base64.b64decode(payload["content"]).decode("utf-8")


def verify_public_repository(repository: str) -> dict:
    payload = request_json(f"{API}/repos/{repository}")
    if payload.get("full_name", "").casefold() != repository.casefold():
        raise ValueError(f"GitHub returned unexpected repository identity for {repository}")
    if payload.get("private") is not False or payload.get("visibility") != "public":
        raise ValueError(f"Registry target is not public: {repository}")
    return payload


def verify_github_link(url: str, known_repositories: set[str]) -> None:
    parsed = urlparse(url)
    parts = [part for part in parsed.path.split("/") if part]
    if parsed.netloc.casefold() not in {"github.com", "www.github.com"}:
        return
    if len(parts) < 2 or parts[0].casefold() != OWNER.casefold():
        return
    repository = f"{parts[0]}/{parts[1]}"
    if repository not in known_repositories:
        # Links to the account profile itself are valid; unknown repo links are not.
        if len(parts) == 2 and repository.casefold() == OWNER.casefold():
            return
        raise ValueError(f"README links to repository outside public registry: {url}")
    verify_public_repository(repository)
    if len(parts) >= 5 and parts[2] in {"blob", "tree"}:
        ref, path = parts[3], "/".join(parts[4:])
        payload = request_json(api_path(repository, path, ref))
        if isinstance(payload, list):
            if parts[2] != "tree":
                raise ValueError(f"Expected a file but GitHub returned a directory: {url}")
        elif (
            not isinstance(payload, dict)
            or payload.get("path") != path
            or payload.get("type") not in {"file", "dir"}
        ):
            raise ValueError(f"Broken GitHub evidence link: {url}")
    elif len(parts) >= 3 and parts[2] in {"issues", "pull", "discussions", "releases"}:
        endpoint = {"issues": "issues", "pull": "pulls", "discussions": "discussions", "releases": "releases"}[parts[2]]
        if len(parts) >= 4:
            request_json(f"{API}/repos/{repository}/{endpoint}/{parts[3]}")


def verify_readme(repository: str, known_repositories: set[str]) -> tuple[str, int]:
    readme = read_repo_file(repository, "README.md")
    links = 0
    for match in MARKDOWN_LINK.finditer(readme):
        target = match.group(1).strip().split()[0].strip("<>")
        if not target or target.startswith(("mailto:", "tel:", "#")):
            continue
        parsed = urlparse(target)
        if parsed.scheme in {"http", "https"}:
            verify_github_link(target, known_repositories)
        elif not parsed.scheme:
            path = target.split("#", 1)[0].split("?", 1)[0]
            if path:
                resolved = str(PurePosixPath(path))
                if not resolved.startswith("/"):
                    parent = PurePosixPath("README.md").parent
                    resolved = str(parent / resolved)
                if resolved.startswith("../") or resolved == "..":
                    raise ValueError(f"{repository}: README relative link escapes repository: {target}")
                request_json(api_path(repository, resolved, "main"))
        links += 1

    workflow_names = {
        item["name"]
        for item in request_json(api_path(repository, ".github/workflows", "main"))
        if item.get("type") == "file"
    }
    for workflow in BADGE_WORKFLOW.findall(readme):
        if workflow not in workflow_names:
            raise ValueError(f"{repository}: CI badge references missing workflow {workflow}")
    return readme, links


def significant_words(value: str) -> set[str]:
    return {
        word.casefold()
        for word in re.findall(r"[A-Za-z0-9]+", value)
        if len(word) > 3 and word.casefold() not in SKIP_WORDS
    }


def main() -> int:
    registry = json.loads(open("config/project_registry.json", encoding="utf-8").read())
    policy = registry.get("visibility_policy", {})
    if policy.get("public_registry_contains_only_public_repositories") is not True:
        raise ValueError("Public-only registry policy must remain enabled")
    if policy.get("private_source_ingestion_enabled") is not False:
        raise ValueError("Private source ingestion must remain disabled")
    if policy.get("private_code_or_operational_data_must_never_be_exported") is not True:
        raise ValueError("Private export prohibition must remain enabled")

    projects = registry["projects"]
    repositories = {project["repository"] for project in projects}
    if len(repositories) != len(projects):
        raise ValueError("Duplicate repository in public project registry")
    if any(not repo.startswith(OWNER + "/") for repo in repositories):
        raise ValueError("Registry contains repository outside the approved owner")

    profile, profile_links = verify_readme(PROFILE_REPO, repositories)
    for project in projects:
        repository = project["repository"]
        metadata = verify_public_repository(repository)
        readme, link_count = verify_readme(repository, repositories)
        name_terms = significant_words(project["name"])
        readme_terms = significant_words(readme)
        if name_terms and not (name_terms & readme_terms):
            raise ValueError(f"{repository}: registry project name is not reflected in README")
        if repository not in profile:
            raise ValueError(f"Profile README omits canonical project link: {repository}")
        print(
            f"PASS {repository}: public={metadata['visibility']}, "
            f"README_links={link_count}, registry_name_in_README=yes"
        )

    # The portfolio source is private; do not read or ingest it here. Check only its public URL.
    page = request_text(PORTFOLIO_URL)
    if "<html" not in page.casefold():
        raise ValueError("Public portfolio URL did not return an HTML document")
    if "my-portfolio-a9ec7" not in page and "portfolio" not in page.casefold():
        raise ValueError("Public portfolio response does not resemble the expected site")

    print(f"PASS profile README: all {len(projects)} public registry projects linked; links={profile_links}")
    print(f"PASS public portfolio endpoint: {PORTFOLIO_URL}")
    print(f"PASS privacy boundary: checked {len(repositories)} declared public repositories only")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (HTTPError, URLError, TimeoutError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"QUALITY GATE FAILED: {exc}", file=sys.stderr)
        sys.exit(1)

#!/usr/bin/env python3
"""Cross-repository integrity checks for the curated public engineering ecosystem.

This gate reads only repositories declared public in project_registry.json.
It never discovers, lists, or reads private repositories.
"""
from __future__ import annotations

import base64
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
import os
import posixpath
import re
import sys
import time
from functools import lru_cache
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
EVIDENCE_TABLE = re.compile(r"\|\s*Claim\s*\|\s*Evidence\s*\|\s*Maturity\s*\|\s*Last verified\s*\|", re.IGNORECASE)
BADGE_WORKFLOW = re.compile(r"/actions/workflows/([^/?#]+\.ya?ml)/badge\.svg")
SKIP_WORDS = {"and", "for", "the", "with", "through", "from", "into", "systems", "research"}


def retry_delay(headers, attempt: int) -> float:
    """Return a bounded Retry-After or exponential-backoff delay."""
    retry_after = (headers or {}).get("Retry-After")
    if retry_after:
        try:
            return min(30.0, max(0.0, float(retry_after)))
        except (TypeError, ValueError):
            try:
                retry_at = parsedate_to_datetime(retry_after)
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=timezone.utc)
                delay = (retry_at - datetime.now(timezone.utc)).total_seconds()
                return min(30.0, max(0.0, delay))
            except (TypeError, ValueError, OverflowError):
                pass
    return min(float(2**attempt), 30.0)


MAX_GET_ATTEMPTS = 5
TRANSIENT_HTTP_STATUSES = {408, 425, 429, 500, 502, 503, 504}


@lru_cache(maxsize=512)
def request_json(url: str):
    """Fetch/cache GitHub GETs with bounded retries for transient failures."""
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}),
    }
    request = Request(url, headers=headers)
    for attempt in range(MAX_GET_ATTEMPTS):
        try:
            with urlopen(request, timeout=20) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            lowered = detail.casefold()
            remaining = exc.headers.get("X-RateLimit-Remaining")
            primary_limit = exc.code == 403 and (
                remaining == "0" or "api rate limit exceeded" in lowered
            ) and "secondary rate limit" not in lowered
            secondary_limit = exc.code == 429 or (
                exc.code == 403 and (
                    "secondary rate limit" in lowered or "abuse detection" in lowered
                )
            )
            retryable = secondary_limit or exc.code in TRANSIENT_HTTP_STATUSES
            if primary_limit:
                reset = exc.headers.get("X-RateLimit-Reset")
                if not reset:
                    raise ValueError(
                        "GitHub primary API rate limit is exhausted; "
                        "configure REPOSITORY_READ_TOKEN with read-only "
                        "access to the declared public repositories."
                    ) from exc
                try:
                    wait_seconds = max(int(reset) - int(time.time()), 0)
                except ValueError:
                    wait_seconds = 60
                if wait_seconds > 15:
                    raise ValueError(
                        "GitHub primary API rate limit is exhausted; "
                        "configure REPOSITORY_READ_TOKEN with read-only "
                        "access to the declared public repositories. "
                        f"Rate limit reset is in approximately {wait_seconds}s."
                    ) from exc
                if attempt == MAX_GET_ATTEMPTS - 1:
                    raise ValueError(
                        "GitHub primary API rate limit remained exhausted "
                        "after bounded retries."
                    ) from exc
                if wait_seconds:
                    time.sleep(wait_seconds)
                continue
            if retryable and attempt < MAX_GET_ATTEMPTS - 1:
                delay = retry_delay(exc.headers, attempt)
                exc.close()
                time.sleep(delay)
                continue
            summary = " ".join(detail.split())[:400] or exc.reason
            raise ValueError(
                f"GitHub API HTTP {exc.code} for {url}: {summary}"
            ) from exc
        except (URLError, TimeoutError, ConnectionError):
            if attempt == MAX_GET_ATTEMPTS - 1:
                raise
            time.sleep(min(float(2**attempt), 30.0))


def request_text(url: str) -> str:
    """Fetch public raw text with the same bounded transient retry policy."""
    request = Request(url, headers={"User-Agent": "public-ecosystem-quality-gate"})
    for attempt in range(MAX_GET_ATTEMPTS):
        try:
            with urlopen(request, timeout=20) as response:
                return response.read().decode("utf-8")
        except HTTPError as exc:
            if exc.code not in TRANSIENT_HTTP_STATUSES or attempt == MAX_GET_ATTEMPTS - 1:
                raise
            delay = retry_delay(exc.headers, attempt)
            exc.close()
            time.sleep(delay)
        except (URLError, TimeoutError, ConnectionError):
            if attempt == MAX_GET_ATTEMPTS - 1:
                raise
            time.sleep(min(float(2**attempt), 30.0))
    raise RuntimeError("Unreachable retry state")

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


def verify_github_link(url: str, known_repositories: set[str], supporting_repositories: set[str] | None = None) -> None:
    parsed = urlparse(url)
    parts = [part for part in parsed.path.split("/") if part]
    if parsed.netloc.casefold() not in {"github.com", "www.github.com"}:
        return
    if len(parts) < 2 or parts[0].casefold() != OWNER.casefold():
        return
    repository = f"{parts[0]}/{parts[1]}"
    supporting_repositories = supporting_repositories or set()
    if repository not in known_repositories and repository not in supporting_repositories:
        # Links to the account profile itself are valid; unknown repo links are not.
        if len(parts) == 2 and repository.casefold() == OWNER.casefold():
            return
        raise ValueError(f"GitHub link targets repository outside approved public allowlists: {url}")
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


def verify_readme(repository: str, known_repositories: set[str], supporting_repositories: set[str] | None = None) -> tuple[str, int]:
    readme = read_repo_file(repository, "README.md")
    links = 0
    for match in MARKDOWN_LINK.finditer(readme):
        target = match.group(1).strip().split()[0].strip("<>")
        if not target or target.startswith(("mailto:", "tel:", "#")):
            continue
        parsed = urlparse(target)
        if parsed.scheme in {"http", "https"}:
            try:
                verify_github_link(target, known_repositories, supporting_repositories)
            except ValueError as exc:
                raise ValueError(f"{repository}:README.md: {exc}") from exc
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


def markdown_targets(markdown: str):
    """Yield inline Markdown destinations, excluding titles and angle brackets."""
    for match in MARKDOWN_LINK.finditer(markdown):
        raw = match.group(1).strip()
        if not raw:
            continue
        target = raw.split('"', 1)[0].split("'", 1)[0].strip().split()[0].strip("<>")
        if target:
            yield target


def verify_markdown_file(repository: str, path: str, content: str, known_repositories: set[str], branch: str, supporting_repositories: set[str] | None = None) -> int:
    checked = 0
    for target in markdown_targets(content):
        if target.startswith(("mailto:", "tel:", "#")):
            continue
        parsed = urlparse(target)
        if parsed.scheme in {"http", "https"}:
            try:
                verify_github_link(target, known_repositories, supporting_repositories)
            except ValueError as exc:
                raise ValueError(f"{repository}:{path}: {exc}") from exc
        elif not parsed.scheme:
            relative = parsed.path.split("#", 1)[0].split("?", 1)[0]
            if relative:
                resolved = posixpath.normpath(posixpath.join(posixpath.dirname(path), relative))
                if resolved == ".." or resolved.startswith("../") or resolved.startswith("/"):
                    raise ValueError(f"{repository}: Markdown link escapes repository: {path} -> {target}")
                payload = request_json(api_path(repository, resolved, branch))
                if isinstance(payload, list):
                    # GitHub's Contents API returns a listing for directories.
                    # A trailing slash makes directory intent explicit in Markdown.
                    if not relative.endswith("/") or not payload:
                        raise ValueError(
                            f"{repository}: expected a file or explicitly linked non-empty directory: {path} -> {target}"
                        )
                elif not isinstance(payload, dict) or payload.get("type") != "file":
                    raise ValueError(
                        f"{repository}: Markdown target is neither a file nor a directory: {path} -> {target}"
                    )
        checked += 1
    return checked


def verify_documentation(repository: str, known_repositories: set[str], branch: str, supporting_repositories: set[str] | None = None) -> int:
    """Check README and Markdown under docs/ without enumerating account repositories."""
    tree = request_json(f"{API}/repos/{repository}/git/trees/{quote(branch, safe='')}?recursive=1")
    if tree.get("truncated"):
        raise ValueError(f"{repository}: Git tree was truncated; documentation scan is incomplete")
    markdown_paths = [
        item["path"] for item in tree.get("tree", [])
        if item.get("type") == "blob"
        and item["path"].lower().endswith(".md")
        and (item["path"].lower() == "readme.md" or item["path"].startswith("docs/"))
    ]
    total = 0
    for path in markdown_paths:
        content = request_text(
            f"https://raw.githubusercontent.com/{repository}/{quote(branch, safe='')}/{quote(path, safe='/')}"
        )
        total += verify_markdown_file(repository, path, content, known_repositories, branch, supporting_repositories)
    return total


def verify_evidence_ledger(repository: str, evidence_url: str) -> None:
    parsed = urlparse(evidence_url)
    prefix = f"/{repository}/blob/"
    if parsed.netloc.casefold() not in {"github.com", "www.github.com"} or not parsed.path.startswith(prefix):
        return
    parts = parsed.path.split("/")
    if len(parts) < 6:
        return
    path = "/".join(parts[5:])
    if path != "docs/EVIDENCE.md":
        return
    branch = parts[4]
    ledger = read_repo_file(repository, path, branch)
    if not EVIDENCE_TABLE.search(ledger):
        raise ValueError(f"{repository}: evidence ledger must include Claim, Evidence, Maturity and Last verified columns")
    if not re.search(r"\bL[0-3]\b", ledger):
        raise ValueError(f"{repository}: evidence ledger has no explicit maturity level")
    if not re.search(r"\b(no|not|never|does not|do not|without)\b", ledger, re.IGNORECASE):
        raise ValueError(f"{repository}: evidence ledger should state explicit limitations")


def significant_words(value: str) -> set[str]:
    return {
        word.casefold()
        for word in re.findall(r"[A-Za-z0-9]+", value)
        if len(word) > 3 and word.casefold() not in SKIP_WORDS
    }


def verify_profile_project_link(repository: str, profile: str) -> None:
    """Require public projects to be linked, but do not require a profile to link to itself."""
    if repository != PROFILE_REPO and repository not in profile:
        raise ValueError(f"Profile README omits canonical project link: {repository}")


def verify_relationships(registry: dict, projects: list[dict]) -> int:
    """Validate that every declared relationship connects known project IDs."""
    project_ids = {project.get("project_id") for project in projects}
    if None in project_ids or "" in project_ids or len(project_ids) != len(projects):
        raise ValueError("Project IDs must be present and unique before relationship validation")

    allowed_types = set(registry.get("relationship_types", []))
    if not allowed_types:
        raise ValueError("Relationship registry must declare allowed relationship types")

    seen = set()
    relationships = registry.get("relationships", [])
    if not isinstance(relationships, list):
        raise ValueError("Relationships must be a list")

    for index, relationship in enumerate(relationships):
        source = relationship.get("from")
        target = relationship.get("to")
        kind = relationship.get("type")
        reason = relationship.get("reason")
        label = f"relationship[{index}]"
        if source not in project_ids or target not in project_ids:
            raise ValueError(f"{label}: references an unknown project ID ({source!r} -> {target!r})")
        if source == target:
            raise ValueError(f"{label}: self-referential project relationships are not allowed")
        if kind not in allowed_types:
            raise ValueError(f"{label}: relationship type is not declared: {kind!r}")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"{label}: a non-empty rationale is required")
        identity = (source, target, kind)
        if identity in seen:
            raise ValueError(f"{label}: duplicate relationship {identity}")
        seen.add(identity)

    return len(relationships)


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
    relationship_registry = json.loads(open("config/project_relationships.json", encoding="utf-8").read())
    relationship_count = verify_relationships(relationship_registry, projects)
    print(f"PASS project relationships: {relationship_count} links reference known projects with declared types and rationales")
    repositories = {project["repository"] for project in projects}
    supporting_repositories = set(registry.get("supporting_public_repositories", []))
    if repositories & supporting_repositories:
        raise ValueError("Supporting repositories must not duplicate canonical project repositories")
    if any(not repo.startswith(OWNER + "/") for repo in supporting_repositories):
        raise ValueError("Supporting repository is outside the approved owner")
    for repository in supporting_repositories:
        verify_public_repository(repository)
    if len(repositories) != len(projects):
        raise ValueError("Duplicate repository in public project registry")
    if any(not repo.startswith(OWNER + "/") for repo in repositories):
        raise ValueError("Registry contains repository outside the approved owner")

    profile, profile_links = verify_readme(PROFILE_REPO, repositories, supporting_repositories)
    profile_doc_links = verify_documentation(PROFILE_REPO, repositories, "main", supporting_repositories)
    linked_profile_projects = 0
    for project in projects:
        repository = project["repository"]
        metadata = verify_public_repository(repository)
        readme, link_count = verify_readme(repository, repositories, supporting_repositories)
        # In pull-request workflows, inspect this repository's proposed branch rather
        # than its unchanged default branch. Other ecosystem repositories remain
        # pinned to their live default branches.
        default_branch = metadata.get("default_branch") or "main"
        workflow_repository = os.environ.get("GITHUB_REPOSITORY", "").casefold()
        workflow_head_ref = os.environ.get("GITHUB_HEAD_REF", "").strip()
        scan_branch = (
            workflow_head_ref
            if workflow_head_ref and repository.casefold() == workflow_repository
            else default_branch
        )
        documentation_links = verify_documentation(
            repository, repositories, scan_branch, supporting_repositories
        )
        verify_evidence_ledger(repository, project["evidence_url"])
        name_terms = significant_words(project["name"])
        readme_terms = significant_words(readme)
        if name_terms and not (name_terms & readme_terms):
            raise ValueError(f"{repository}: registry project name is not reflected in README")
        verify_profile_project_link(repository, profile)
        if repository != PROFILE_REPO:
            linked_profile_projects += 1
        print(
            f"PASS {repository}: public={metadata['visibility']}, "
            f"README_links={link_count}, docs_links={documentation_links}, registry_name_in_README=yes"
        )

    # The portfolio source is private; do not read or ingest it here. Check only its public URL.
    page = request_text(PORTFOLIO_URL)
    if "<html" not in page.casefold():
        raise ValueError("Public portfolio URL did not return an HTML document")
    if "my-portfolio-a9ec7" not in page and "portfolio" not in page.casefold():
        raise ValueError("Public portfolio response does not resemble the expected site")

    print(f"PASS profile README: all {linked_profile_projects} external public registry projects linked; README_links={profile_links}, docs_links={profile_doc_links}")
    print(f"PASS public portfolio endpoint: {PORTFOLIO_URL}")
    print(f"PASS privacy boundary: checked {len(repositories)} declared public repositories only")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (HTTPError, URLError, TimeoutError, ValueError, KeyError, json.JSONDecodeError) as exc:
        print(f"QUALITY GATE FAILED: {exc}", file=sys.stderr)
        sys.exit(1)

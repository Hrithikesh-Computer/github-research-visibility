#!/usr/bin/env python3
"""Check the GitHub Pages/content surfaces against the canonical brand contract."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOKENS = {
    "--color-canvas": "#F7F8FA",
    "--color-surface": "#FFFFFF",
    "--color-surface-subtle": "#EEF1F6",
    "--color-ink": "#172033",
    "--color-muted": "#5F6B7A",
    "--color-border": "#DDE3EC",
    "--color-accent": "#3157D5",
    "--color-accent-subtle": "#E9EEFF",
    "--color-deep": "#111A2E",
    "--color-on-dark": "#F7F9FC",
    "--color-on-dark-muted": "#C3CDE0",
    "--color-accent-soft": "#B9F3DD",
    "--color-success": "#18734E",
    "--color-warning": "#8A5A00",
    "--color-danger": "#B42318",
    "--color-info": "#2458A6",
}


def validate_brand(root: Path = ROOT) -> list[str]:
    errors: list[str] = []
    css_path = root / "dashboard" / "styles.css"
    media_path = root / "config" / "media.json"
    content_path = root / "config" / "content.json"
    brief_path = root / "templates" / "content-author-context.md"
    workflow_path = root / "docs" / "content-author-context-workflow.md"

    try:
        css = css_path.read_text(encoding="utf-8")
        media = json.loads(media_path.read_text(encoding="utf-8"))
        content = json.loads(content_path.read_text(encoding="utf-8"))
        brief = brief_path.read_text(encoding="utf-8")
        workflow = workflow_path.read_text(encoding="utf-8")
    except (OSError, json.JSONDecodeError) as exc:
        return [f"Unable to read brand surface inputs: {exc}"]

    for token, value in TOKENS.items():
        pattern = rf"{re.escape(token)}\s*:\s*{re.escape(value)}\s*;"
        if not re.search(pattern, css, flags=re.IGNORECASE):
            errors.append(f"dashboard/styles.css is missing canonical token {token}={value}")

    if re.search(r"--color-([a-z-]+)\s*:\s*var\(--color-\1\)", css):
        errors.append("dashboard/styles.css contains a self-referencing color token")
    normalized_css = re.sub(r"\s+", "", css)
    for required in (
        "font-family:var(--font-body)",
        "background:var(--color-deep)",
        "outline:3px solid var(--color-accent)",
        "outline-color:var(--color-accent-soft)",
    ):
        if required not in normalized_css:
            errors.append(f"dashboard/styles.css is missing required semantic rule: {required}")

    expected_media = {
        "background": "0x111A2E",
        "panel": "0x172033",
        "accent": "0xB9F3DD",
    }
    for key, value in expected_media.items():
        if media.get("video", {}).get(key) != value:
            errors.append(f"config/media.json video.{key} must be {value}")

    policy = content.get("editorial_policy", {})
    for key in (
        "only_source_supported_claims",
        "include_source_references",
        "state_unknown_validation_status",
        "no_unverified_impact_claims",
    ):
        if policy.get(key) is not True:
            errors.append(f"config/content.json must keep editorial_policy.{key}=true")
    if policy.get("private_sources_allowed") is not False:
        errors.append("Private-source content generation must remain disabled")
    if policy.get("direct_publish") is not False:
        errors.append("Direct publishing must remain disabled")

    if "precise, measured, useful, and accountable" not in brief:
        errors.append("Author brief is missing the canonical voice pillars")
    if "canonical portfolio voice" not in workflow:
        errors.append("Editorial workflow is missing the canonical voice reference")

    return errors


def main() -> int:
    errors = validate_brand()
    if errors:
        for error in errors:
            print(f"BRAND DRIFT: {error}", file=sys.stderr)
        return 1
    print("Brand drift check passed: dashboard tokens, media palette, and editorial guardrails align.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

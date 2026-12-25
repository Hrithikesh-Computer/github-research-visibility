"""Pure helpers for public application readiness checks."""
from __future__ import annotations

import re
from collections.abc import Iterable, Mapping


def classify_page_heading(
    expected_heading: str,
    page_title: str,
    body_text: str,
) -> str | None:
    """Classify rendered app copy before falling back to the document title.

    Returns heading when the expected copy appears in the body, title_only
    when only the document title matches, and None for unrelated pages.
    """
    pattern = re.compile(re.escape(expected_heading), re.IGNORECASE)
    if pattern.search(body_text):
        return "heading"
    if pattern.search(page_title):
        return "title_only"
    return None


def count_passed_interactions(results: Iterable[Mapping[str, object]]) -> int:
    """Count explicitly passed interaction records; ignore missing or malformed values."""
    passed = 0
    for item in results:
        interaction = item.get("interaction")
        if isinstance(interaction, Mapping) and interaction.get("status") == "passed":
            passed += 1
    return passed

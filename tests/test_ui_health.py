"""Tests for public application page readiness classification."""
from scripts.ui_health import classify_page_heading


def test_visible_body_heading_wins_over_document_title() -> None:
    result = classify_page_heading(
        "LLM Provider Resilience Lab",
        "LLM Provider Resilience Lab",
        "LLM Provider Resilience Lab\nOffline simulation",
    )
    assert result == "heading"


def test_body_heading_is_case_insensitive() -> None:
    result = classify_page_heading(
        "Research Intelligence Workspace",
        "Streamlit",
        "research intelligence workspace\nEvidence collection",
    )
    assert result == "heading"


def test_title_is_only_a_fallback_when_body_has_no_heading() -> None:
    result = classify_page_heading(
        "Possibility Explorer",
        "Possibility Explorer",
        "Loading application shell",
    )
    assert result == "title_only"


def test_unrelated_error_page_is_not_misclassified_as_application() -> None:
    result = classify_page_heading(
        "Research Intelligence Workspace",
        "Not Found",
        "You do not have access to this app or it does not exist",
    )
    assert result is None


def test_count_passed_interactions_ignores_missing_and_malformed_values() -> None:
    from scripts.ui_health import count_passed_interactions

    assert count_passed_interactions([
        {"interaction": {"status": "passed"}},
        {"interaction": {"status": "failed"}},
        {"interaction": None},
        {},
        {"interaction": "passed"},
    ]) == 1

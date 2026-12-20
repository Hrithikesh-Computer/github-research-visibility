import unittest
from unittest.mock import patch

from scripts.check_cross_repository_quality import (
    markdown_targets,
    significant_words,
    verify_evidence_ledger,
    verify_github_link,
    verify_markdown_file,
)


class CrossRepositoryQualityTests(unittest.TestCase):
    def test_extracts_inline_markdown_targets(self):
        targets = list(markdown_targets(
            "[guide](docs/guide.md) ![badge](https://github.com/org/repo/actions/workflows/ci.yml/badge.svg)"
        ))
        self.assertEqual(targets, [
            "docs/guide.md",
            "https://github.com/org/repo/actions/workflows/ci.yml/badge.svg",
        ])

    def test_significant_words_ignores_generic_terms(self):
        self.assertEqual(
            significant_words("Agentic AI Systems Engineering"),
            {"agentic", "engineering"},
        )

    @patch("scripts.check_cross_repository_quality.request_json")
    def test_nested_relative_links_resolve_from_document_directory(self, request_json):
        request_json.return_value = {"type": "file", "path": "docs/guide.md"}
        checked = verify_markdown_file(
            "Hrithikesh-Computer/example",
            "docs/overview.md",
            "[Guide](guide.md)",
            {"Hrithikesh-Computer/example"},
            "main",
        )
        self.assertEqual(checked, 1)
        self.assertIn("/contents/docs/guide.md?ref=main", request_json.call_args.args[0])

    @patch("scripts.check_cross_repository_quality.request_json")
    def test_rejects_relative_links_that_escape_repository(self, request_json):
        with self.assertRaises(ValueError):
            verify_markdown_file(
                "Hrithikesh-Computer/example",
                "docs/overview.md",
                "[Outside](../../../private/file.md)",
                {"Hrithikesh-Computer/example"},
                "main",
            )
        request_json.assert_not_called()

    @patch("scripts.check_cross_repository_quality.verify_public_repository")
    def test_accepts_explicitly_allowlisted_support_repository(self, verify_public):
        verify_github_link(
            "https://github.com/Hrithikesh-Computer/my-portfolio-website/pull/8",
            {"Hrithikesh-Computer/production-agentic-ai"},
            {"Hrithikesh-Computer/my-portfolio-website"},
        )
        verify_public.assert_called_once_with("Hrithikesh-Computer/my-portfolio-website")

    def test_rejects_unlisted_repository_link(self):
        with self.assertRaises(ValueError):
            verify_github_link(
                "https://github.com/Hrithikesh-Computer/private-project",
                {"Hrithikesh-Computer/production-agentic-ai"},
                set(),
            )

    @patch("scripts.check_cross_repository_quality.read_repo_file")
    def test_requires_structured_evidence_ledger(self, read_repo_file):
        read_repo_file.return_value = (
            "| Claim | Evidence | Maturity | Last verified |\n"
            "|---|---|---|---|\n"
            "| Local tests | [tests](../tests) | L1 | 2026-12-20; no live provider claim |"
        )
        verify_evidence_ledger(
            "Hrithikesh-Computer/example",
            "https://github.com/Hrithikesh-Computer/example/blob/main/docs/EVIDENCE.md",
        )
        read_repo_file.assert_called_once_with(
            "Hrithikesh-Computer/example", "docs/EVIDENCE.md", "main"
        )

    @patch("scripts.check_cross_repository_quality.read_repo_file")
    def test_rejects_evidence_ledger_without_maturity(self, read_repo_file):
        read_repo_file.return_value = (
            "| Claim | Evidence | Maturity | Last verified |\n"
            "|---|---|---|---|\n"
            "| Local tests | [tests](../tests) | unknown | reviewed |"
        )
        with self.assertRaises(ValueError):
            verify_evidence_ledger(
                "Hrithikesh-Computer/example",
                "https://github.com/Hrithikesh-Computer/example/blob/main/docs/EVIDENCE.md",
            )


if __name__ == "__main__":
    unittest.main()

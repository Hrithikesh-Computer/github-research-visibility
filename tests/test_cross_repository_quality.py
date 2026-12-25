import io
import json
import unittest
from email.message import Message
from unittest.mock import MagicMock, patch

from scripts import check_cross_repository_quality as quality
from scripts.check_cross_repository_quality import (
    markdown_targets,
    significant_words,
    verify_evidence_ledger,
    verify_github_link,
    verify_markdown_file,
    verify_profile_project_link,
    verify_relationships,
)


class CrossRepositoryQualityTests(unittest.TestCase):

    def test_request_json_caches_successful_api_reads(self):
        quality.request_json.cache_clear()
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"ok": true}'
        with patch.object(quality, "urlopen", return_value=response) as urlopen:
            first = quality.request_json("https://api.github.com/test/cache")
            second = quality.request_json("https://api.github.com/test/cache")
        self.assertEqual(first, {"ok": True})
        self.assertEqual(second, {"ok": True})
        urlopen.assert_called_once()
        quality.request_json.cache_clear()

    def test_request_json_retries_primary_rate_limit(self):
        quality.request_json.cache_clear()
        headers = Message()
        headers["X-RateLimit-Remaining"] = "0"
        headers["X-RateLimit-Reset"] = "1"
        error = quality.HTTPError(
            "https://api.github.com/test/retry",
            403,
            "rate limited",
            headers,
            io.BytesIO(b'{"message":"API rate limit exceeded"}'),
        )
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"ok": true}'
        with patch.object(quality, "urlopen", side_effect=[error, response]) as urlopen, patch.object(quality.time, "sleep"):
            result = quality.request_json("https://api.github.com/test/retry")
        self.assertEqual(result, {"ok": True})
        self.assertEqual(urlopen.call_count, 2)
        quality.request_json.cache_clear()


    def test_request_json_fails_fast_when_primary_quota_will_not_reset_soon(self):
        quality.request_json.cache_clear()
        headers = Message()
        headers["X-RateLimit-Remaining"] = "0"
        headers["X-RateLimit-Reset"] = "4600"
        error = quality.HTTPError(
            "https://api.github.com/test/quota",
            403,
            "forbidden",
            headers,
            io.BytesIO(b'{"message":"API rate limit exceeded for installation"}'),
        )
        with patch.object(quality, "urlopen", side_effect=error), patch.object(quality.time, "time", return_value=1000), patch.object(quality.time, "sleep") as sleep:
            with self.assertRaisesRegex(ValueError, "REPOSITORY_READ_TOKEN"):
                quality.request_json("https://api.github.com/test/quota")
        sleep.assert_not_called()
        quality.request_json.cache_clear()

    def test_request_json_reports_permission_403_without_retrying(self):
        quality.request_json.cache_clear()
        headers = Message()
        error = quality.HTTPError(
            "https://api.github.com/test/forbidden",
            403,
            "forbidden",
            headers,
            io.BytesIO(b'{"message":"Resource not accessible by integration"}'),
        )
        with patch.object(quality, "urlopen", side_effect=error) as urlopen:
            with self.assertRaisesRegex(ValueError, "Resource not accessible by integration"):
                quality.request_json("https://api.github.com/test/forbidden")
        urlopen.assert_called_once()
        quality.request_json.cache_clear()

    def test_profile_readme_does_not_need_to_link_to_itself(self):
        verify_profile_project_link(quality.PROFILE_REPO, "# Profile source")

    def test_profile_readme_must_link_to_external_canonical_projects(self):
        with self.assertRaisesRegex(ValueError, "omits canonical project link"):
            verify_profile_project_link("Hrithikesh-Computer/example", "# Profile source")
        verify_profile_project_link(
            "Hrithikesh-Computer/example",
            "[Example](https://github.com/Hrithikesh-Computer/example)",
        )

    def test_accepts_relationships_between_registered_projects(self):
        registry = {
            "relationship_types": ["complements", "showcases"],
            "relationships": [
                {"from": "a", "to": "b", "type": "complements", "reason": "Distinct layers."}
            ],
        }
        self.assertEqual(
            verify_relationships(registry, [{"project_id": "a"}, {"project_id": "b"}]),
            1,
        )

    def test_rejects_relationship_to_unknown_project(self):
        registry = {
            "relationship_types": ["complements"],
            "relationships": [
                {"from": "a", "to": "missing", "type": "complements", "reason": "Invalid target."}
            ],
        }
        with self.assertRaisesRegex(ValueError, "unknown project ID"):
            verify_relationships(registry, [{"project_id": "a"}])

    def test_rejects_undeclared_relationship_type_and_duplicate_edges(self):
        unknown_type = {
            "relationship_types": ["complements"],
            "relationships": [
                {"from": "a", "to": "b", "type": "depends_on", "reason": "Not allowed."}
            ],
        }
        with self.assertRaisesRegex(ValueError, "not declared"):
            verify_relationships(unknown_type, [{"project_id": "a"}, {"project_id": "b"}])

        duplicate = {
            "relationship_types": ["complements"],
            "relationships": [
                {"from": "a", "to": "b", "type": "complements", "reason": "First."},
                {"from": "a", "to": "b", "type": "complements", "reason": "Duplicate."},
            ],
        }
        with self.assertRaisesRegex(ValueError, "duplicate relationship"):
            verify_relationships(duplicate, [{"project_id": "a"}, {"project_id": "b"}])

    def test_rejects_self_relationship_and_missing_rationale(self):
        self_ref = {
            "relationship_types": ["complements"],
            "relationships": [
                {"from": "a", "to": "a", "type": "complements", "reason": "Self."}
            ],
        }
        with self.assertRaisesRegex(ValueError, "self-referential"):
            verify_relationships(self_ref, [{"project_id": "a"}])

        no_reason = {
            "relationship_types": ["complements"],
            "relationships": [
                {"from": "a", "to": "b", "type": "complements", "reason": " "}
            ],
        }
        with self.assertRaisesRegex(ValueError, "non-empty rationale"):
            verify_relationships(no_reason, [{"project_id": "a"}, {"project_id": "b"}])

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

    def test_rejects_private_portfolio_repository_even_if_linked(self):
        with self.assertRaises(ValueError):
            verify_github_link(
                "https://github.com/Hrithikesh-Computer/my-portfolio-website/pull/8",
                {"Hrithikesh-Computer/production-agentic-ai"},
                set(),
            )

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


    def test_request_json_retries_transient_503_responses(self):
        quality.request_json.cache_clear()
        failures = [
            quality.HTTPError(
                "https://api.github.com/test/transient",
                503,
                "Backend.max_conn reached",
                Message(),
                io.BytesIO(b"temporary backend saturation"),
            )
            for _ in range(4)
        ]
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"ok": true}'
        with (
            patch.object(quality, "urlopen", side_effect=[*failures, response]) as urlopen,
            patch.object(quality.time, "sleep") as sleep,
        ):
            result = quality.request_json("https://api.github.com/test/transient")
        self.assertEqual(result, {"ok": True})
        self.assertEqual(urlopen.call_count, 5)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [1.0, 2.0, 4.0, 8.0])
        quality.request_json.cache_clear()

    def test_request_text_retries_transient_503_responses(self):
        failures = [
            quality.HTTPError(
                "https://raw.githubusercontent.com/example/repo/main/README.md",
                503,
                "Backend.max_conn reached",
                Message(),
                io.BytesIO(b"temporary backend saturation"),
            )
            for _ in range(4)
        ]
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b"# README"
        with (
            patch.object(quality, "urlopen", side_effect=[*failures, response]) as urlopen,
            patch.object(quality.time, "sleep") as sleep,
        ):
            result = quality.request_text(
                "https://raw.githubusercontent.com/example/repo/main/README.md"
            )
        self.assertEqual(result, "# README")
        self.assertEqual(urlopen.call_count, 5)
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [1.0, 2.0, 4.0, 8.0])


if __name__ == "__main__":
    unittest.main()

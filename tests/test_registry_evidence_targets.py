import json
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from scripts.validate_ecosystem_registry import verify_evidence_target


class EvidenceTargetTests(unittest.TestCase):
    @patch("scripts.validate_ecosystem_registry.urlopen")
    def test_verifies_file_target_with_explicit_ref(self, urlopen):
        response = unittest.mock.MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps({
            "path": "docs/EVIDENCE.md",
            "type": "file",
        }).encode()
        urlopen.return_value = response

        verify_evidence_target(
            "https://github.com/Hrithikesh-Computer/production-agentic-ai/blob/main/docs/EVIDENCE.md",
            "Hrithikesh-Computer/production-agentic-ai",
            "test-token",
        )

        request = urlopen.call_args.args[0]
        self.assertIn("/contents/docs/EVIDENCE.md?ref=main", request.full_url)
        self.assertEqual(request.get_header("Authorization"), "Bearer test-token")

    @patch("scripts.validate_ecosystem_registry.urlopen")
    def test_verifies_repository_root_without_api_file_lookup(self, urlopen):
        verify_evidence_target(
            "https://github.com/Hrithikesh-Computer/research-prerequisites",
            "Hrithikesh-Computer/research-prerequisites",
        )
        urlopen.assert_not_called()

    def test_rejects_evidence_url_for_another_repository(self):
        with self.assertRaises(RuntimeError):
            verify_evidence_target(
                "https://github.com/other/repo/blob/main/README.md",
                "Hrithikesh-Computer/production-agentic-ai",
            )

    def test_rejects_unsupported_evidence_url_shape(self):
        with self.assertRaises(RuntimeError):
            verify_evidence_target(
                "https://github.com/Hrithikesh-Computer/production-agentic-ai/issues/1",
                "Hrithikesh-Computer/production-agentic-ai",
            )

    @patch("scripts.validate_ecosystem_registry.urlopen")
    def test_fails_closed_when_github_cannot_resolve_target(self, urlopen):
        urlopen.side_effect = HTTPError("https://api.github.com", 404, "Not Found", {}, None)
        with self.assertRaises(RuntimeError):
            verify_evidence_target(
                "https://github.com/Hrithikesh-Computer/production-agentic-ai/blob/main/docs/MISSING.md",
                "Hrithikesh-Computer/production-agentic-ai",
            )


if __name__ == "__main__":
    unittest.main()

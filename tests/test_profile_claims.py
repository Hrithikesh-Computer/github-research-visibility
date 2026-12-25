import unittest

from scripts.check_profile_claims import validate_profile_claims


def registry():
    return {"projects": [
        {"repository": "owner/public-repo", "visibility": "public"},
        {"repository": "owner/private-repo", "visibility": "private"},
    ]}


def valid_document():
    return {"schema_version": 1, "claims": [{
        "id": "sample-claim", "claim": "A bounded claim.",
        "repository": "owner/public-repo",
        "evidence": ["src/example.py", "docs/evidence.md"],
        "maturity": "local_reference",
        "limitation": "Synthetic local reference only.",
    }]}


class ProfileClaimValidationTests(unittest.TestCase):
    def test_accepts_claim_linked_to_public_registry_and_evidence(self):
        self.assertEqual(len(validate_profile_claims(registry(), valid_document())), 1)

    def test_rejects_repository_missing_from_public_registry(self):
        document = valid_document()
        document["claims"][0]["repository"] = "owner/unlisted"
        with self.assertRaisesRegex(ValueError, "not present as public"):
            validate_profile_claims(registry(), document)

    def test_rejects_private_repository(self):
        document = valid_document()
        document["claims"][0]["repository"] = "owner/private-repo"
        with self.assertRaisesRegex(ValueError, "not present as public"):
            validate_profile_claims(registry(), document)

    def test_rejects_claim_without_limitation(self):
        document = valid_document()
        del document["claims"][0]["limitation"]
        with self.assertRaisesRegex(ValueError, "missing required fields"):
            validate_profile_claims(registry(), document)

    def test_rejects_unsupported_maturity(self):
        document = valid_document()
        document["claims"][0]["maturity"] = "production-proven"
        with self.assertRaisesRegex(ValueError, "unsupported maturity"):
            validate_profile_claims(registry(), document)

    def test_rejects_path_traversal(self):
        document = valid_document()
        document["claims"][0]["evidence"] = ["../private/file.py"]
        with self.assertRaisesRegex(ValueError, "unsafe evidence path"):
            validate_profile_claims(registry(), document)

    def test_rejects_duplicate_claim_ids(self):
        document = valid_document()
        document["claims"].append(dict(document["claims"][0]))
        with self.assertRaisesRegex(ValueError, "duplicate claim id"):
            validate_profile_claims(registry(), document)

    def test_rejects_missing_evidence(self):
        document = valid_document()
        document["claims"][0]["evidence"] = []
        with self.assertRaisesRegex(ValueError, "non-empty list"):
            validate_profile_claims(registry(), document)


if __name__ == "__main__":
    unittest.main()

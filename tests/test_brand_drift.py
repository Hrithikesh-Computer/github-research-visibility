from __future__ import annotations

import unittest
from pathlib import Path

from scripts.check_brand_drift import ROOT, validate_brand


class BrandDriftTests(unittest.TestCase):
    def test_public_dashboard_and_content_follow_canonical_brand_contract(self) -> None:
        self.assertEqual(validate_brand(ROOT), [])


if __name__ == "__main__":
    unittest.main()

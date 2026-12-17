import importlib.util
from pathlib import Path
import unittest

MODULE = Path(__file__).parents[1] / "scripts" / "generate_visibility_report.py"
SPEC = importlib.util.spec_from_file_location("visibility_source", MODULE)
SOURCE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(SOURCE)


class ResearchScoringTests(unittest.TestCase):
    def test_code_change_ranks_above_docs_only(self):
        code_score = SOURCE.score_commit(["src/agent.py"], "Refine agent state handling")
        docs_score = SOURCE.score_commit(["README.md", "docs/overview.md"], "Update docs")
        self.assertGreater(code_score, docs_score)

    def test_test_change_receives_signal(self):
        score = SOURCE.score_commit(["tests/test_policy.py"], "Add regression test")
        self.assertGreater(score, 0)

    def test_empty_change_is_zero(self):
        self.assertEqual(SOURCE.score_commit([]), 0)

    def test_docs_only_is_low_signal(self):
        self.assertLess(SOURCE.score_commit(["README.md", "docs/design.md"], "Clarify documentation"), 3)


if __name__ == "__main__":
    unittest.main()

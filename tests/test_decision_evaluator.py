import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import evaluate_decision_options as evaluator


def option(option_id, name, scores):
    return {
        "option_id": option_id,
        "name": name,
        "summary": f"Evidence-backed summary for {name}.",
        "evidence_ids": [f"evidence-{option_id}"],
        "scores": scores,
    }


class DecisionEvaluatorTests(unittest.TestCase):
    def setUp(self):
        self.payload = {
            "schema_version": 1,
            "decision_id": "decision-001",
            "question": "Which architecture should be implemented first?",
            "options": [
                option("balanced", "Balanced", {
                    "feasibility": 4, "reliability": 4, "evidence_strength": 4,
                    "cost_efficiency": 3, "adaptability": 4, "experimentation_value": 3,
                }),
                option("safe", "Lowest risk", {
                    "feasibility": 3, "reliability": 5, "evidence_strength": 4,
                    "cost_efficiency": 2, "adaptability": 3, "experimentation_value": 1,
                }),
                option("cheap", "Lowest cost", {
                    "feasibility": 4, "reliability": 3, "evidence_strength": 3,
                    "cost_efficiency": 5, "adaptability": 3, "experimentation_value": 2,
                }),
                option("adaptive", "Most adaptable", {
                    "feasibility": 3, "reliability": 3, "evidence_strength": 3,
                    "cost_efficiency": 3, "adaptability": 5, "experimentation_value": 3,
                }),
                option("experiment", "Most experimental", {
                    "feasibility": 2, "reliability": 2, "evidence_strength": 2,
                    "cost_efficiency": 2, "adaptability": 4, "experimentation_value": 5,
                }),
            ],
        }

    def test_returns_five_distinct_decision_lenses(self):
        result = evaluator.evaluate(self.payload, "2026-12-24T00:00:00Z")
        self.assertEqual(result["selections"]["best_overall"], "balanced")
        self.assertEqual(result["selections"]["lowest_risk"], "safe")
        self.assertEqual(result["selections"]["lowest_cost"], "cheap")
        self.assertEqual(result["selections"]["most_adaptable"], "adaptive")
        self.assertEqual(result["selections"]["most_experimental"], "experiment")
        self.assertEqual(result["ranking"][0]["evidence_ids"], ["evidence-balanced"])


    def test_evidence_references_can_be_validated_against_a_ledger(self):
        result = evaluator.evaluate(
            self.payload,
            "2026-12-24T00:00:00Z",
            known_evidence_ids={f"evidence-{item['option_id']}" for item in self.payload["options"]},
        )
        self.assertTrue(any("All evidence IDs were found" in item for item in result["caveats"]))

    def test_unknown_evidence_reference_fails_closed(self):
        with self.assertRaisesRegex(ValueError, "unknown evidence IDs"):
            evaluator.evaluate(self.payload, known_evidence_ids={"evidence-balanced"})

    def test_result_is_proposal_only_and_human_owned(self):
        result = evaluator.evaluate(self.payload, "2026-12-24T00:00:00Z")
        self.assertEqual(result["decision_owner"], "human")
        self.assertEqual(result["authority_ceiling"], "L2_propose")
        self.assertEqual(result["status"], "proposal_only")

    def test_evaluation_identity_is_stable_for_same_input(self):
        first = evaluator.evaluate(self.payload, "2026-12-24T00:00:00Z")
        second = evaluator.evaluate(self.payload, "2026-12-25T00:00:00Z")
        self.assertEqual(first["evaluation_id"], second["evaluation_id"])
        self.assertEqual(first["input_sha256"], second["input_sha256"])

    def test_ties_are_resolved_deterministically_by_option_id(self):
        tied = {
            "schema_version": 1,
            "decision_id": "decision-tie",
            "question": "Which equally rated option should be listed first?",
            "options": [
                option("zeta", "Zeta", {
                    "feasibility": 3, "reliability": 3, "evidence_strength": 3,
                    "cost_efficiency": 3, "adaptability": 3, "experimentation_value": 3,
                }),
                option("alpha", "Alpha", {
                    "feasibility": 3, "reliability": 3, "evidence_strength": 3,
                    "cost_efficiency": 3, "adaptability": 3, "experimentation_value": 3,
                }),
            ],
        }
        result = evaluator.evaluate(tied, "2026-12-24T00:00:00Z")
        self.assertEqual(result["selections"]["best_overall"], "alpha")

    def test_duplicate_option_ids_are_rejected(self):
        duplicate = dict(self.payload)
        duplicate["options"] = [self.payload["options"][0], self.payload["options"][0]]
        with self.assertRaisesRegex(ValueError, "unique"):
            evaluator.evaluate(duplicate)

    def test_invalid_rating_is_rejected_by_schema(self):
        invalid = dict(self.payload)
        invalid["options"] = [dict(item) for item in self.payload["options"]]
        invalid["options"][0] = dict(invalid["options"][0])
        invalid["options"][0]["scores"] = dict(invalid["options"][0]["scores"])
        invalid["options"][0]["scores"]["reliability"] = 6
        with self.assertRaisesRegex(ValueError, "maximum"):
            evaluator.evaluate(invalid)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Deterministic, evidence-linked decision support; never approves or executes."""
import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_DIR = ROOT / "schemas"
WEIGHTS = {
    "feasibility": 0.25,
    "reliability": 0.25,
    "evidence_strength": 0.20,
    "cost_efficiency": 0.15,
    "adaptability": 0.15,
}


def load_schema(name):
    schema = json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def validate(value, validator, label):
    errors = sorted(validator.iter_errors(value), key=lambda error: list(error.path))
    if errors:
        first = errors[0]
        location = "/".join(str(part) for part in first.path) or "<root>"
        raise ValueError(f"{label} invalid at {location}: {first.message}")


def load_evidence_ids(path):
    """Read unique evidence IDs from the private/public evidence JSONL supplied by the operator."""
    known = set()
    with Path(path).open(encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"evidence JSONL is malformed at line {line_number}") from exc
            evidence_id = record.get("id") if isinstance(record, dict) else None
            if not isinstance(evidence_id, str) or not evidence_id:
                raise ValueError(f"evidence JSONL line {line_number} has no non-empty string id")
            if evidence_id in known:
                raise ValueError(f"evidence JSONL contains duplicate id: {evidence_id}")
            known.add(evidence_id)
    return known


def overall_score(scores):
    return sum(WEIGHTS[key] * scores[key] for key in WEIGHTS)


def evaluate(payload, evaluated_at=None, known_evidence_ids=None):
    validate(payload, load_schema("decision_input.schema.json"), "decision input")
    options = payload["options"]
    ids = [option["option_id"] for option in options]
    if len(ids) != len(set(ids)):
        raise ValueError("option_id values must be unique")
    if known_evidence_ids is not None:
        referenced = {evidence_id for option in options for evidence_id in option["evidence_ids"]}
        missing = referenced - set(known_evidence_ids)
        if missing:
            raise ValueError("decision input references unknown evidence IDs: " + ", ".join(sorted(missing)))

    rows = []
    for option in options:
        scores = option["scores"]
        total = overall_score(scores)
        rows.append({
            "option_id": option["option_id"],
            "overall_score": round(total, 4),
            "risk_score": round(5.0 - scores["reliability"], 4),
            "experimentation_value": round(scores["experimentation_value"], 4),
            "_scores": scores,
        })

    best = sorted(
        rows,
        key=lambda row: (
            -row["overall_score"],
            -row["_scores"]["reliability"],
            -row["_scores"]["evidence_strength"],
            row["option_id"],
        ),
    )
    lowest_risk = sorted(
        rows,
        key=lambda row: (
            row["risk_score"],
            -row["overall_score"],
            -row["_scores"]["evidence_strength"],
            row["option_id"],
        ),
    )
    lowest_cost = sorted(
        rows,
        key=lambda row: (
            -row["_scores"]["cost_efficiency"],
            -row["overall_score"],
            -row["_scores"]["evidence_strength"],
            row["option_id"],
        ),
    )
    most_adaptable = sorted(
        rows,
        key=lambda row: (
            -row["_scores"]["adaptability"],
            -row["overall_score"],
            -row["_scores"]["evidence_strength"],
            row["option_id"],
        ),
    )
    most_experimental = sorted(
        rows,
        key=lambda row: (
            -row["_scores"]["experimentation_value"],
            -row["_scores"]["evidence_strength"],
            -row["_scores"]["reliability"],
            row["option_id"],
        ),
    )

    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    timestamp = evaluated_at or dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")
    result = {
        "schema_version": 1,
        "contract_id": "decision_evaluation.v1",
        "evaluation_id": "decision-eval-" + digest[:32],
        "decision_id": payload["decision_id"],
        "question": payload["question"],
        "input_sha256": digest,
        "evaluated_at": timestamp,
        "scoring_method": "weighted_mcda_v1",
        "weights": WEIGHTS,
        "ranking": [
            {
                "option_id": row["option_id"],
                "overall_score": row["overall_score"],
                "risk_score": row["risk_score"],
                "experimentation_value": row["experimentation_value"],
                "evidence_ids": next(option["evidence_ids"] for option in options if option["option_id"] == row["option_id"]),
            }
            for row in best
        ],
        "selections": {
            "best_overall": best[0]["option_id"],
            "lowest_risk": lowest_risk[0]["option_id"],
            "lowest_cost": lowest_cost[0]["option_id"],
            "most_adaptable": most_adaptable[0]["option_id"],
            "most_experimental": most_experimental[0]["option_id"],
        },
        "decision_owner": "human",
        "authority_ceiling": "L2_propose",
        "status": "proposal_only",
        "caveats": [
            ("All evidence IDs were found in the supplied evidence JSONL; existence does not establish source quality or claim correctness." if known_evidence_ids is not None else "Evidence IDs are carried through but not checked against an evidence ledger; pass --evidence-jsonl to validate references."),
            "Ratings are supplied by a human or an evidence appraisal process; the evaluator does not verify the underlying evidence.",
            "Scores are comparative decision support, not probabilities, guarantees, or objective truth.",
            "The five selections may identify the same option; category overlap is intentional.",
            "The human decision owner must review evidence, assumptions, constraints and trade-offs before deciding.",
            "This evaluation does not approve experiments, authorize repository changes, or permit external publication.",
        ],
    }
    validate(result, load_schema("decision_evaluation.schema.json"), "decision evaluation")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Path to a decision input JSON file.")
    parser.add_argument("--output", help="Optional output JSON path; defaults to stdout.")
    parser.add_argument("--evidence-jsonl", help="Optional evidence JSONL file used to validate every referenced evidence ID.")
    args = parser.parse_args()
    payload = json.loads(Path(args.input).read_text(encoding="utf-8"))
    known_evidence_ids = load_evidence_ids(args.evidence_jsonl) if args.evidence_jsonl else None
    result = evaluate(payload, known_evidence_ids=known_evidence_ids)
    rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)


if __name__ == "__main__":
    main()

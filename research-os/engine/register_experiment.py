"""Register a reproducible experiment specification; does not execute it."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
try:
    from .experiment_engine import register_experiment_spec, ExperimentError
except ImportError:
    from experiment_engine import register_experiment_spec, ExperimentError


def load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ExperimentError(f"Cannot read valid JSON: {path}") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True)
    parser.add_argument("--benchmark", required=True)
    parser.add_argument("--reviewer", required=True)
    parser.add_argument("--approval-notes", required=True)
    parser.add_argument("--ledger", default="research-os/workspace/experiments/specs.jsonl")
    args = parser.parse_args()
    result = register_experiment_spec(load(args.spec), load(args.benchmark), args.reviewer, args.approval_notes, args.ledger)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    try:
        main()
    except ExperimentError as exc:
        raise SystemExit(f"Experiment registration blocked: {exc}")

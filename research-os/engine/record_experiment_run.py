"""Record a completed run receipt. This CLI never launches experiment code."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
try:
    from .experiment_engine import record_experiment_run, ExperimentError
except ImportError:
    from experiment_engine import record_experiment_run, ExperimentError


def load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ExperimentError(f"Cannot read valid JSON: {path}") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", required=True)
    parser.add_argument("--specs", default="research-os/workspace/experiments/specs.jsonl")
    parser.add_argument("--runs", default="research-os/workspace/experiments/runs.jsonl")
    args = parser.parse_args()
    print(json.dumps(record_experiment_run(load(args.receipt), args.specs, args.runs), indent=2))


if __name__ == "__main__":
    try:
        main()
    except ExperimentError as exc:
        raise SystemExit(f"Run receipt blocked: {exc}")

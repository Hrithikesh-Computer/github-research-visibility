#!/usr/bin/env python3
"""Accept a manually completed benchmark record linked to an approved review."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from benchmark_acceptance import accept_benchmark_record, BenchmarkAcceptanceError


def read_json(path: str):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BenchmarkAcceptanceError(f"Cannot read valid JSON from {path}") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", required=True, help="Complete manually reviewed benchmark record JSON")
    parser.add_argument("--reviews", default="research-os/workspace/review/decisions.jsonl")
    parser.add_argument("--accepted", default="research-os/workspace/benchmarks/accepted.jsonl")
    args = parser.parse_args()
    result = accept_benchmark_record(read_json(args.record), args.reviews, args.accepted)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BenchmarkAcceptanceError as exc:
        raise SystemExit(f"Benchmark acceptance blocked: {exc}")

#!/usr/bin/env python3
"""Ingest a Workbench export after loading its manifest and candidate JSON."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from review_decisions import ingest_review_export, ReviewDecisionError


def load_json(path: str):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ReviewDecisionError(f"Cannot read valid JSON from {path}") from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", required=True)
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--candidates", required=True, help="JSON array of extracted candidate rows")
    parser.add_argument("--ledger", default="research-os/workspace/review/decisions.jsonl")
    args = parser.parse_args()
    result = ingest_review_export(
        load_json(args.export), load_json(args.manifest), load_json(args.candidates), args.ledger
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ReviewDecisionError as exc:
        raise SystemExit(f"Review ingestion blocked: {exc}")

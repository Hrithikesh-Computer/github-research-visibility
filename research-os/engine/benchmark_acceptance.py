"""Promote manually completed benchmark evidence only after a matching review approval.

This is a provenance and metadata gate, not scientific reproduction or fact checking.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import re
import tempfile
from pathlib import Path
from typing import Any

try:
    from .benchmark_records import validate_benchmark_record
except ImportError:  # Direct script execution from the engine directory
    from benchmark_records import validate_benchmark_record

SOURCE_RE = re.compile(r"src-[a-f0-9]{24}$")
CANDIDATE_RE = re.compile(r"btc-[a-f0-9]{24}$")
DECISION_RE = re.compile(r"rd-[a-f0-9]{24}$")


class BenchmarkAcceptanceError(ValueError):
    pass


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows = []
    with path.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise BenchmarkAcceptanceError(f"Malformed ledger at line {number}") from exc
            if not isinstance(value, dict):
                raise BenchmarkAcceptanceError(f"Ledger line {number} must be an object")
            rows.append(value)
    return rows


def _atomic_write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = "".join(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in rows)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=path.name + ".", delete=False) as tmp:
        tmp.write(payload)
        tmp.flush()
        import os
        os.fsync(tmp.fileno())
        temp_path = Path(tmp.name)
    temp_path.replace(path)


def accept_benchmark_record(
    record: dict[str, Any],
    review_ledger_path: str | Path,
    accepted_ledger_path: str | Path,
) -> dict[str, Any]:
    """Append one complete record linked to an approved visual review decision."""
    if not isinstance(record, dict):
        raise BenchmarkAcceptanceError("Benchmark record must be an object")

    decision_id = record.get("review_decision_id")
    candidate_id = record.get("candidate_id")
    source_id = record.get("source_id")
    page_number = record.get("page_number")
    if not isinstance(decision_id, str) or not DECISION_RE.fullmatch(decision_id):
        raise BenchmarkAcceptanceError("A valid review_decision_id is required")
    if not isinstance(candidate_id, str) or not CANDIDATE_RE.fullmatch(candidate_id):
        raise BenchmarkAcceptanceError("A valid candidate_id is required")
    if not isinstance(source_id, str) or not SOURCE_RE.fullmatch(source_id):
        raise BenchmarkAcceptanceError("A valid source_id is required")
    if isinstance(page_number, bool) or not isinstance(page_number, int) or page_number < 1:
        raise BenchmarkAcceptanceError("A positive source page_number is required")

    reviews = _read_jsonl(Path(review_ledger_path))
    matches = [row for row in reviews if row.get("decision_id") == decision_id]
    if len(matches) != 1:
        raise BenchmarkAcceptanceError("Exactly one matching review decision must exist")
    review = matches[0]
    if review.get("status") != "approved":
        raise BenchmarkAcceptanceError("Only approved visual review decisions can be promoted")
    if review.get("candidate_id") != candidate_id or review.get("source_id") != source_id:
        raise BenchmarkAcceptanceError("Review decision candidate/source provenance mismatch")
    if review.get("page_number") != page_number:
        raise BenchmarkAcceptanceError("Benchmark page does not match approved review page")

    required_review_fields = ("reviewer", "reviewed_at", "pdf_sha256", "raw_row_sha256")
    if any(not review.get(field) for field in required_review_fields):
        raise BenchmarkAcceptanceError("Review decision is missing required provenance fields")

    core = {key: value for key, value in record.items() if key not in {
        "review_decision_id", "candidate_id", "reviewed_by", "reviewed_at",
        "review_notes",
    }}
    findings = validate_benchmark_record(core)
    if findings:
        raise BenchmarkAcceptanceError("Benchmark metadata invalid: " + ", ".join(findings))
    if core.get("review_status") != "reviewed":
        raise BenchmarkAcceptanceError("Accepted benchmark record must have review_status='reviewed'")
    if core.get("independently_reproduced") is not False:
        raise BenchmarkAcceptanceError("Independent reproduction must remain false unless separately evidenced")
    if core.get("reported_by_source") is not True:
        raise BenchmarkAcceptanceError("Source-reported status must be explicit")
    if not isinstance(record.get("reviewed_by"), str) or record["reviewed_by"].strip() != review["reviewer"]:
        raise BenchmarkAcceptanceError("Benchmark reviewer must match the approved review decision")
    if record.get("reviewed_at") != review["reviewed_at"]:
        raise BenchmarkAcceptanceError("Benchmark review timestamp must match the approved review decision")
    if not isinstance(record.get("review_notes"), str) or not record["review_notes"].strip():
        raise BenchmarkAcceptanceError("A non-empty benchmark review note is required")

    identity = json.dumps({
        key: core.get(key) for key in (
            "source_id", "page_number", "task", "model", "dataset", "dataset_split",
            "metric", "metric_unit", "metric_value", "metric_direction",
            "evaluation_protocol", "shot_count", "data_contamination_policy",
        )
    }, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    expected_id = "bm-" + hashlib.sha256(identity.encode()).hexdigest()[:24]
    if core.get("benchmark_id") != expected_id:
        raise BenchmarkAcceptanceError("benchmark_id does not match canonical benchmark identity")

    accepted = _read_jsonl(Path(accepted_ledger_path))
    existing = [row for row in accepted if row.get("benchmark_id") == expected_id]
    if existing:
        stored = {key: value for key, value in existing[0].items() if key not in {"acceptance_status", "accepted_at", "scientific_validation"}}
        if stored == record:
            return {"accepted": False, "idempotent": True, "benchmark_id": expected_id}
        raise BenchmarkAcceptanceError("A conflicting accepted benchmark record already exists")

    accepted_record = dict(record)
    accepted_record["acceptance_status"] = "accepted_metadata_review"
    accepted_record["accepted_at"] = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    accepted_record["scientific_validation"] = "not_established"
    _atomic_write_jsonl(Path(accepted_ledger_path), accepted + [accepted_record])
    return {
        "accepted": True,
        "idempotent": False,
        "benchmark_id": expected_id,
        "ledger_path": str(accepted_ledger_path),
        "warning": "Accepted means metadata and visual-review provenance passed. It does not mean the result was independently reproduced.",
    }

"""Validate and persist human review decisions for extracted research candidates.

Approval here means the extraction candidate was visually reviewed. It does NOT
automatically create an accepted benchmark record or assert scientific truth.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import datetime as dt
import re
import tempfile
from pathlib import Path
from typing import Any

SOURCE_RE = re.compile(r"src-[a-f0-9]{24}$")
SHA_RE = re.compile(r"[a-f0-9]{64}$")
CANDIDATE_RE = re.compile(r"btc-[a-f0-9]{24}$")
DECISIONS = {"approved", "rejected"}
LEDGER_SCHEMA = 1


class ReviewDecisionError(ValueError):
    pass


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows = []
    with path.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ReviewDecisionError(f"Malformed review ledger at line {number}") from exc
            if not isinstance(row, dict):
                raise ReviewDecisionError(f"Review ledger line {number} is not an object")
            rows.append(row)
    return rows


def ingest_review_export(
    export: dict[str, Any],
    manifest: dict[str, Any],
    candidates: list[dict[str, Any]],
    ledger_path: str | Path,
) -> dict[str, Any]:
    """Validate an exported review file and append decisions idempotently."""
    if not isinstance(export, dict) or export.get("schema_version") != LEDGER_SCHEMA:
        raise ReviewDecisionError("Unsupported review export schema")
    if not isinstance(manifest, dict):
        raise ReviewDecisionError("Review manifest is required")
    source_id = manifest.get("source_id")
    pdf_sha = manifest.get("pdf_sha256")
    if not isinstance(source_id, str) or not SOURCE_RE.fullmatch(source_id):
        raise ReviewDecisionError("Invalid manifest source ID")
    if not isinstance(pdf_sha, str) or not SHA_RE.fullmatch(pdf_sha):
        raise ReviewDecisionError("Invalid manifest PDF checksum")
    if export.get("source_id") != source_id or export.get("pdf_sha256") != pdf_sha:
        raise ReviewDecisionError("Export source ID or PDF checksum does not match manifest")
    if not isinstance(export.get("decisions"), list) or not export["decisions"]:
        raise ReviewDecisionError("Export must contain at least one decision")

    known = {}
    for row in candidates:
        if not isinstance(row, dict):
            continue
        candidate_id = row.get("candidate_id")
        if isinstance(candidate_id, str) and CANDIDATE_RE.fullmatch(candidate_id):
            if row.get("source_id") != source_id:
                continue
            known[candidate_id] = row

    accepted_pages = set()
    for page in manifest.get("pages", []):
        if isinstance(page, dict) and isinstance(page.get("page_number"), int):
            accepted_pages.add(page["page_number"])

    existing = _read_jsonl(Path(ledger_path))
    by_id = {row.get("candidate_id"): row for row in existing}
    prepared = []
    seen = set()
    for item in export["decisions"]:
        if not isinstance(item, dict):
            raise ReviewDecisionError("Each decision must be an object")
        candidate_id = item.get("candidate_id")
        if not isinstance(candidate_id, str) or not CANDIDATE_RE.fullmatch(candidate_id):
            raise ReviewDecisionError("Invalid candidate ID")
        if candidate_id in seen:
            raise ReviewDecisionError(f"Duplicate candidate decision in export: {candidate_id}")
        seen.add(candidate_id)
        candidate = known.get(candidate_id)
        if candidate is None:
            raise ReviewDecisionError(f"Candidate not present in supplied candidate set: {candidate_id}")
        page_number = candidate.get("page_number")
        if page_number not in accepted_pages or item.get("page_number") != page_number:
            raise ReviewDecisionError("Candidate page does not match the source review manifest")
        if item.get("source_id") != source_id:
            raise ReviewDecisionError("Decision source ID does not match manifest")
        evidence_sha = item.get("evidence_sha256")
        candidate_evidence_sha = candidate.get("evidence_sha256")
        if evidence_sha != candidate_evidence_sha:
            raise ReviewDecisionError("Decision evidence checksum does not match candidate")
        status = item.get("status")
        if status not in DECISIONS:
            raise ReviewDecisionError("Decision status must be approved or rejected")
        reviewer = item.get("reviewer")
        notes = item.get("notes")
        if not isinstance(reviewer, str) or not reviewer.strip() or len(reviewer) > 200:
            raise ReviewDecisionError("A reviewer identifier (1–200 characters) is required")
        if not isinstance(notes, str) or not notes.strip() or len(notes) > 5000:
            raise ReviewDecisionError("A review rationale (1–5000 characters) is required")
        old = by_id.get(candidate_id)
        if old:
            if old.get("status") == status and old.get("reviewer") == reviewer.strip() and old.get("notes") == notes.strip() and old.get("pdf_sha256") == pdf_sha:
                continue
            raise ReviewDecisionError(f"Conflicting prior decision exists for {candidate_id}; use an explicit amendment workflow")
        reviewed_at = item.get("reviewed_at")
        if not isinstance(reviewed_at, str):
            raise ReviewDecisionError("A valid review timestamp is required")
        try:
            parsed_time = dt.datetime.fromisoformat(reviewed_at.replace("Z", "+00:00"))
            if parsed_time.tzinfo is None:
                raise ValueError("timezone required")
        except ValueError as exc:
            raise ReviewDecisionError("Review timestamp must be ISO-8601 with timezone") from exc
        prepared.append({
            "schema_version": LEDGER_SCHEMA,
            "decision_id": "rd-" + hashlib.sha256((source_id + "|" + candidate_id + "|" + status + "|" + reviewer.strip() + "|" + notes.strip()).encode()).hexdigest()[:24],
            "candidate_id": candidate_id,
            "source_id": source_id,
            "pdf_sha256": pdf_sha,
            "page_number": page_number,
            "status": status,
            "reviewer": reviewer.strip(),
            "notes": notes.strip(),
            "reviewed_at": parsed_time.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "ingested_at": _utc_now(),
            "evidence_sha256": candidate.get("evidence_sha256"),
            "raw_row_sha256": hashlib.sha256(str(candidate.get("raw_row_text", "")).encode()).hexdigest(),
            "scientific_validation": "not_established",
        })

    if prepared:
        path = Path(ledger_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        all_rows = existing + prepared
        payload = "".join(json.dumps(row, sort_keys=True, ensure_ascii=False) + "\n" for row in all_rows)
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=path.name + ".", delete=False) as tmp:
            tmp.write(payload)
            tmp.flush()
            import os
            os.fsync(tmp.fileno())
            temp_path = Path(tmp.name)
        temp_path.replace(path)
    return {
        "accepted": len(prepared),
        "idempotent_skips": len(export["decisions"]) - len(prepared),
        "ledger_path": str(ledger_path),
        "decision_ids": [row["decision_id"] for row in prepared],
        "warning": "Approved means visually reviewed extraction only; it does not establish scientific truth or create an accepted benchmark record.",
    }

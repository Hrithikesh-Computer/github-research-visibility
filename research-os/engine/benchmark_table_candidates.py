"""Extract review candidates from PDF page text; never claim table verification.

The parser only detects numeric rows and requires explicit context metadata supplied
by a reviewer or upstream source record. It does not infer model/dataset semantics.
"""
from __future__ import annotations
import hashlib
import re
from typing import Any

NUMBER = re.compile(r"(?<![A-Za-z0-9_.-])[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?%?(?![A-Za-z0-9_.-])")
METRIC_CUES = re.compile(r"\b(accuracy|exact match|f1|f1-score|precision|recall|bleu|rouge|latency|throughput|perplexity|pass@\d+)\b", re.I)
MODEL_CUES = re.compile(r"\b(gpt[-\w.]*|llama[-\w.]*|mistral[-\w.]*|claude[-\w.]*|gemini[-\w.]*|t5[-\w.]*|bert[-\w.]*|[a-z][\w.-]*(?:\s+(?:\d+(?:\.\d+)*[bB]?|base|large|small|xl)){0,2})\b", re.I)


def _numeric_tokens(line: str) -> list[str]:
    return [match.group(0) for match in NUMBER.finditer(line)]


def extract_benchmark_candidates(page_records: list[dict[str, Any]], source_id: str,
                                  context: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Return page-anchored candidates. Missing context remains explicitly null."""
    context = context or {}
    if not re.fullmatch(r"src-[a-f0-9]{24}", source_id):
        raise ValueError("source_id must be a canonical Research OS source ID")
    candidates = []
    for page in page_records:
        page_number = page.get("page_number")
        if isinstance(page_number, bool) or not isinstance(page_number, int) or page_number < 1:
            continue
        text = page.get("text") or ""
        for line_number, raw_line in enumerate(text.splitlines(), 1):
            line = " ".join(raw_line.split())
            values = _numeric_tokens(line)
            metric_match = METRIC_CUES.search(line)
            if not values or not metric_match or len(line) < 8:
                continue
            model_match = MODEL_CUES.search(line)
            identity = "|".join([source_id, str(page_number), str(line_number), line])
            candidates.append({
                "candidate_id": "btc-" + hashlib.sha256(identity.encode()).hexdigest()[:24],
                "source_id": source_id,
                "page_number": page_number,
                "line_number": line_number,
                "raw_row_text": line[:2000],
                "metric_candidate": metric_match.group(1).lower(),
                "numeric_values": values,
                "model_candidate": model_match.group(0) if model_match else None,
                "task": context.get("task"),
                "dataset": context.get("dataset"),
                "dataset_split": context.get("dataset_split"),
                "evaluation_protocol": context.get("evaluation_protocol"),
                "extraction_method": "metric_cue_numeric_line_v1",
                "review_status": "needs_review",
                "review_notes": "Candidate only: verify table boundaries, column headers, model, dataset, units, and value alignment against the rendered PDF page.",
            })
    return candidates

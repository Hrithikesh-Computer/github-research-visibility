"""Validate benchmark evidence and decide whether two results are comparable.

This module intentionally does not infer missing experimental metadata.
"""
from __future__ import annotations
import math
import re
from typing import Any

REQUIRED = {"benchmark_id","source_id","page_number","task","model","dataset","dataset_split","metric","metric_value","metric_direction","evaluation_protocol","review_status"}
DIRECTIONS = {"higher_is_better","lower_is_better"}
REVIEW_STATUSES = {"candidate","reviewed","rejected"}
COMPARISON_FIELDS = ("task","dataset","dataset_split","metric","metric_unit","metric_direction","evaluation_protocol","shot_count","data_contamination_policy")

class BenchmarkRecordError(ValueError):
    pass

def validate_benchmark_record(record: dict[str, Any]) -> list[str]:
    findings: list[str] = []
    if not isinstance(record, dict):
        return ["record_not_object"]
    findings.extend("missing_" + field for field in sorted(REQUIRED - record.keys()))
    if record.get("benchmark_id") and not re.fullmatch(r"bm-[a-f0-9]{12,64}", str(record["benchmark_id"])):
        findings.append("invalid_benchmark_id")
    if record.get("source_id") and not re.fullmatch(r"src-[a-f0-9]{24}", str(record["source_id"])):
        findings.append("invalid_source_id")
    page = record.get("page_number")
    if page is not None and (isinstance(page, bool) or not isinstance(page, int) or page < 1):
        findings.append("invalid_page_number")
    value = record.get("metric_value")
    if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)):
        findings.append("invalid_metric_value")
    if "metric_direction" in record and record["metric_direction"] not in DIRECTIONS:
        findings.append("invalid_metric_direction")
    if "review_status" in record and record["review_status"] not in REVIEW_STATUSES:
        findings.append("invalid_review_status")
    for field in ("task","model","dataset","dataset_split","metric","evaluation_protocol"):
        if field in record and (not isinstance(record[field], str) or not record[field].strip()):
            findings.append("invalid_" + field)
    if "shot_count" in record and record["shot_count"] is not None:
        shots = record["shot_count"]
        if isinstance(shots, bool) or not isinstance(shots, int) or shots < 0:
            findings.append("invalid_shot_count")
    return findings

def require_valid_benchmark_record(record: dict[str, Any]) -> dict[str, Any]:
    findings = validate_benchmark_record(record)
    if findings:
        raise BenchmarkRecordError(", ".join(findings))
    return record

def compare_benchmark_records(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    """Compare metadata conservatively; never infer missing conditions."""
    left_findings = validate_benchmark_record(left)
    right_findings = validate_benchmark_record(right)
    if left_findings or right_findings:
        return {"comparable":False,"status":"insufficient_metadata","left_findings":left_findings,"right_findings":right_findings,"mismatches":[]}
    mismatches = [field for field in COMPARISON_FIELDS if left.get(field) != right.get(field)]
    if left["review_status"] != "reviewed" or right["review_status"] != "reviewed":
        return {"comparable":False,"status":"review_required","left_findings":[],"right_findings":[],"mismatches":mismatches}
    return {"comparable":not mismatches,"status":"comparable" if not mismatches else "conditions_differ","left_findings":[],"right_findings":[],"mismatches":mismatches}

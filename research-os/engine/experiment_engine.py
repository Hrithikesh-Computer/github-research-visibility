"""Register reproducible experiment specs and externally produced run receipts.

This module validates and records experiment metadata. It deliberately does not
execute commands, download model weights, or access external infrastructure.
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

ID_RE = re.compile(r"(?:bm|ex|run)-[a-f0-9]{24}$")
SHA_RE = re.compile(r"[a-f0-9]{64}$")


class ExperimentError(ValueError):
    pass


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows = []
    with path.open(encoding="utf-8") as stream:
        for line_no, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ExperimentError(f"Malformed JSONL at line {line_no}") from exc
            if not isinstance(row, dict):
                raise ExperimentError(f"JSONL line {line_no} must be an object")
            rows.append(row)
    return rows


def _append_atomic(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = "".join(_canonical(row) + "\n" for row in rows)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=path.name + ".", delete=False) as tmp:
        tmp.write(data)
        tmp.flush()
        import os
        os.fsync(tmp.fileno())
        temporary = Path(tmp.name)
    temporary.replace(path)


def validate_experiment_spec(spec: dict[str, Any]) -> list[str]:
    if not isinstance(spec, dict):
        return ["spec_not_object"]
    required = {
        "benchmark_id", "hypothesis", "model_name", "model_version",
        "dataset_name", "dataset_version", "dataset_split", "task",
        "metric", "metric_unit", "metric_direction", "evaluation_protocol",
        "code_revision", "configuration", "seed", "environment",
    }
    errors = ["missing_" + key for key in sorted(required - spec.keys())]
    for key in ("hypothesis", "model_name", "model_version", "dataset_name",
                "dataset_version", "dataset_split", "task", "metric",
                "evaluation_protocol", "code_revision"):
        if key in spec and (not isinstance(spec[key], str) or not spec[key].strip()):
            errors.append("invalid_" + key)
    if spec.get("metric_direction") not in {"higher_is_better", "lower_is_better"}:
        errors.append("invalid_metric_direction")
    if not isinstance(spec.get("benchmark_id"), str) or not re.fullmatch(r"bm-[a-f0-9]{12,64}", str(spec.get("benchmark_id", ""))):
        errors.append("invalid_benchmark_id")
    if not isinstance(spec.get("configuration"), dict):
        errors.append("invalid_configuration")
    if not isinstance(spec.get("environment"), dict) or not spec.get("environment"):
        errors.append("invalid_environment")
    seed = spec.get("seed")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        errors.append("invalid_seed")
    try:
        _canonical(spec.get("configuration"))
        _canonical(spec.get("environment"))
    except (TypeError, ValueError):
        errors.append("non_json_configuration_or_environment")
    return errors


def register_experiment_spec(
    spec: dict[str, Any],
    benchmark: dict[str, Any],
    reviewer: str,
    approval_notes: str,
    ledger_path: str | Path,
) -> dict[str, Any]:
    errors = validate_experiment_spec(spec)
    if errors:
        raise ExperimentError("Invalid experiment spec: " + ", ".join(errors))
    benchmark_errors = validate_benchmark_record(benchmark)
    if benchmark_errors:
        raise ExperimentError("Invalid linked benchmark: " + ", ".join(benchmark_errors))
    if benchmark.get("review_status") != "reviewed":
        raise ExperimentError("Experiment must link to a human-reviewed benchmark record")
    if spec["benchmark_id"] != benchmark["benchmark_id"]:
        raise ExperimentError("Experiment benchmark_id does not match linked benchmark")
    if not isinstance(reviewer, str) or not reviewer.strip():
        raise ExperimentError("Approval reviewer is required")
    if not isinstance(approval_notes, str) or not approval_notes.strip():
        raise ExperimentError("Approval rationale is required")

    identity = {key: value for key, value in spec.items() if key not in {"experiment_id"}}
    experiment_id = "ex-" + _digest(identity)[:24]
    row = {
        **spec,
        "experiment_id": experiment_id,
        "spec_sha256": _digest(identity),
        "approval": {"status": "approved", "reviewer": reviewer.strip(),
                     "notes": approval_notes.strip(), "approved_at": _utc_now()},
        "registered_at": _utc_now(),
        "execution_status": "not_started",
    }
    path = Path(ledger_path)
    existing = _read_jsonl(path)
    prior = [item for item in existing if item.get("experiment_id") == experiment_id]
    if prior:
        if prior[0].get("spec_sha256") == row["spec_sha256"]:
            return {"registered": False, "idempotent": True, "experiment_id": experiment_id}
        raise ExperimentError("Conflicting experiment specification exists")
    _append_atomic(path, existing + [row])
    return {"registered": True, "experiment_id": experiment_id, "spec_sha256": row["spec_sha256"]}


def record_experiment_run(
    receipt: dict[str, Any],
    specs_path: str | Path,
    runs_path: str | Path,
) -> dict[str, Any]:
    """Record a completed run receipt produced by a separately controlled executor."""
    if not isinstance(receipt, dict):
        raise ExperimentError("Run receipt must be an object")
    experiment_id = receipt.get("experiment_id")
    if not isinstance(experiment_id, str) or not re.fullmatch(r"ex-[a-f0-9]{24}", experiment_id):
        raise ExperimentError("Invalid experiment_id")
    specs = _read_jsonl(Path(specs_path))
    matches = [row for row in specs if row.get("experiment_id") == experiment_id]
    if len(matches) != 1 or matches[0].get("approval", {}).get("status") != "approved":
        raise ExperimentError("Run requires exactly one approved experiment specification")
    spec = matches[0]
    if receipt.get("spec_sha256") != spec.get("spec_sha256"):
        raise ExperimentError("Run receipt spec checksum mismatch")
    if receipt.get("code_revision") != spec.get("code_revision"):
        raise ExperimentError("Run code revision differs from approved specification")
    metrics = receipt.get("metrics")
    if not isinstance(metrics, dict) or not metrics:
        raise ExperimentError("Run must contain at least one metric")
    for name, value in metrics.items():
        if not isinstance(name, str) or not name.strip() or isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ExperimentError("Metrics must be named finite numeric values")
    environment = receipt.get("environment")
    if not isinstance(environment, dict) or not environment:
        raise ExperimentError("Actual runtime environment must be recorded")
    artifacts = receipt.get("artifacts", [])
    if not isinstance(artifacts, list):
        raise ExperimentError("Artifacts must be a list")
    for artifact in artifacts:
        if not isinstance(artifact, dict) or not isinstance(artifact.get("sha256"), str) or not SHA_RE.fullmatch(artifact["sha256"]):
            raise ExperimentError("Each artifact must include a valid SHA-256")
        if not isinstance(artifact.get("name"), str) or not artifact["name"].strip():
            raise ExperimentError("Each artifact must include a name")
    status = receipt.get("status")
    if status != "completed":
        raise ExperimentError("Only completed run receipts can be recorded")
    identity = {
        "experiment_id": experiment_id,
        "spec_sha256": spec["spec_sha256"],
        "code_revision": receipt["code_revision"],
        "metrics": metrics,
        "environment": environment,
        "artifacts": artifacts,
        "seed": receipt.get("seed"),
    }
    run_id = "run-" + _digest(identity)[:24]
    row = {
        **identity,
        "run_id": run_id,
        "status": "completed",
        "started_at": receipt.get("started_at"),
        "completed_at": receipt.get("completed_at"),
        "recorded_at": _utc_now(),
        "scientific_validation": "not_established",
    }
    path = Path(runs_path)
    existing = _read_jsonl(path)
    prior = [item for item in existing if item.get("run_id") == run_id]
    if prior:
        return {"recorded": False, "idempotent": True, "run_id": run_id}
    _append_atomic(path, existing + [row])
    return {"recorded": True, "run_id": run_id, "warning": "A run receipt is recorded evidence of execution metadata, not proof of scientific validity."}

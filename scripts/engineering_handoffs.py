#!/usr/bin/env python3
"""Create and validate persisted, versioned engineering-stage hand-offs.

Hand-offs are untrusted data references, never execution permissions. This
utility validates schema, expiry, payload integrity, state lineage and evidence
references before a consumer stage proceeds.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas" / "engineering_handoff_v2.schema.json"
HANDOFF_DIR = Path("operations") / "handoffs"
SHA_RE = re.compile(r"^[a-fA-F0-9]{40,64}$")


def utc_now():
    return dt.datetime.now(dt.timezone.utc)


def timestamp(value):
    return value.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z")


def read_jsonl(path):
    path = Path(path)
    if not path.exists():
        return []
    if path.is_symlink():
        raise ValueError(f"Refusing symlinked JSONL file: {path}")
    records = []
    with path.open("r", encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Malformed JSON at {path}:{number}") from exc
            if not isinstance(record, dict):
                raise ValueError(f"Expected object at {path}:{number}")
            records.append(record)
    return records


def safe_file(root, relative):
    root_path = Path(root)
    if root_path.is_symlink():
        raise ValueError("state directory must not be a symlink")
    root = root_path.resolve()
    candidate = Path(relative)
    if candidate.is_absolute() or any(part in ("", ".", "..") for part in candidate.parts):
        raise ValueError("payload_ref must be a normalized relative path")
    path = root
    for part in candidate.parts:
        path = path / part
        if path.is_symlink():
            raise ValueError("payload_ref must not traverse a symlink")
    resolved = path.resolve()
    if root not in resolved.parents:
        raise ValueError("payload_ref escapes the state directory")
    if not resolved.is_file():
        raise ValueError(f"payload file does not exist: {relative}")
    return resolved


def digest(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def snapshot_payload(state_dir, source_ref):
    """Persist a payload under an immutable, content-addressed path."""
    state = Path(state_dir)
    source = safe_file(state, source_ref)
    payload_digest = digest(source)
    source_name = Path(source_ref).name
    stem = re.sub(r"[^A-Za-z0-9_.-]+", "-", Path(source_name).stem).strip(".-")
    suffix = Path(source_name).suffix or ".bin"
    if not stem:
        raise ValueError("payload_ref must have a usable filename")
    operations = state / "operations"
    payload_dir = operations / "payloads"
    if operations.is_symlink() or payload_dir.is_symlink():
        raise ValueError("payload snapshot directories must not be symlinks")
    payload_dir.mkdir(parents=True, exist_ok=True)
    relative = Path("operations") / "payloads" / f"{stem}-{payload_digest}{suffix}"
    target = state / relative
    if target.is_symlink():
        raise ValueError("Refusing symlinked payload snapshot")
    if target.exists():
        if not target.is_file() or digest(target) != payload_digest:
            raise ValueError("Existing content-addressed payload does not match its digest")
        return relative.as_posix()
    fd, temporary = tempfile.mkstemp(prefix=target.name + ".", dir=str(payload_dir))
    try:
        with os.fdopen(fd, "wb") as destination, source.open("rb") as origin:
            shutil.copyfileobj(origin, destination)
            destination.flush()
            os.fsync(destination.fileno())
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    if digest(target) != payload_digest:
        target.unlink(missing_ok=True)
        raise ValueError("Payload snapshot verification failed after write")
    return relative.as_posix()


def load_schema():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return schema


def validate_schema(record):
    validator = Draft202012Validator(load_schema(), format_checker=FormatChecker())
    errors = sorted(validator.iter_errors(record), key=lambda error: list(error.path))
    if errors:
        first = errors[0]
        location = "/".join(str(item) for item in first.path) or "<root>"
        raise ValueError(f"{record.get('contract_id', 'engineering_handoff')} invalid at {location}: {first.message}")


def evidence_ids(state_dir):
    return sorted({
        item["id"] for item in read_jsonl(Path(state_dir) / "evidence.jsonl")
        if isinstance(item.get("id"), str) and item["id"]
    })


def create_handoff(args):
    state_dir = Path(args.state_dir)
    payload = safe_file(state_dir, args.payload_ref)
    payload_sha = digest(payload)
    payload_ref = args.payload_ref
    if getattr(args, "snapshot_payload", False):
        payload_ref = snapshot_payload(state_dir, args.payload_ref)
        payload = safe_file(state_dir, payload_ref)
        if digest(payload) != payload_sha:
            raise ValueError("Immutable payload snapshot digest does not match source")
    source_revision = args.source_state_revision
    if not SHA_RE.fullmatch(source_revision):
        raise ValueError("source_state_revision must be a 40-64 character Git SHA")
    if args.ttl_hours < 1 or args.ttl_hours > 168:
        raise ValueError("ttl_hours must be between 1 and 168")
    now = utc_now()
    refs = evidence_ids(state_dir) if args.include_all_evidence else []
    attempt = args.attempt
    retry_of = args.retry_of
    if attempt < 1:
        raise ValueError("attempt must be at least 1")
    if attempt == 1 and retry_of:
        raise ValueError("retry_of is only valid when attempt is greater than 1")
    if attempt > 1 and not retry_of:
        raise ValueError("attempts after the first require retry_of")
    if retry_of:
        if "/" in retry_of or "\\" in retry_of or retry_of in (".", ".."):
            raise ValueError("retry_of must be a hand-off identifier")
        operations_dir = state_dir / "operations"
        handoff_dir = state_dir / HANDOFF_DIR
        if operations_dir.is_symlink() or handoff_dir.is_symlink():
            raise ValueError("handoff directories must not be symlinks")
        previous_path = handoff_dir / (retry_of + ".json")
        if previous_path.is_symlink() or not previous_path.is_file():
            raise ValueError("retry_of does not identify a persisted hand-off")
        previous = json.loads(previous_path.read_text(encoding="utf-8"))
        validate_schema(previous)
        if previous["status"] != "failed":
            raise ValueError("only a failed hand-off can be retried")
        if previous["attempt"] + 1 != attempt:
            raise ValueError("retry attempt must increment the previous attempt by one")
        if any(previous[field] != value for field, value in (
            ("handoff_type", args.handoff_type),
            ("producer", args.producer),
            ("consumer", args.consumer),
            ("source_state_revision", source_revision),
            ("payload_sha256", payload_sha),
            ("evidence_ids", refs),
        )):
            raise ValueError("retry must preserve the original input, producer and consumer")
    seed = "|".join((
        "engineering_handoff.v2", args.handoff_type, args.producer,
        args.consumer, args.correlation_id, source_revision, payload_sha,
        str(attempt), retry_of or "",
    ))
    idempotency_key = hashlib.sha256(seed.encode("utf-8")).hexdigest()
    record = {
        "schema_version": 2,
        "contract_id": "engineering_handoff.v2",
        "attempt": attempt,
        "handoff_id": "handoff-" + idempotency_key[:32],
        "correlation_id": args.correlation_id,
        "idempotency_key": idempotency_key,
        "handoff_type": args.handoff_type,
        "producer": args.producer,
        "consumer": args.consumer,
        "created_at": timestamp(now),
        "expires_at": timestamp(now + dt.timedelta(hours=args.ttl_hours)),
        "status": "proposed",
        "authority_ceiling": "L2_propose",
        "approval_required": False,
        "evidence_ids": refs,
        "payload_ref": payload_ref,
        "payload_sha256": payload_sha,
        "source_state_revision": source_revision,
        "policy_ref": "governance_pending_gdi_validation",
        "notes": "Data hand-off only; consumer must validate provenance and enforce its own policy.",
    }
    if retry_of:
        record["retry_of"] = retry_of
    validate_schema(record)
    operations_dir = state_dir / "operations"
    target_dir = operations_dir / "handoffs"
    if operations_dir.is_symlink() or target_dir.is_symlink():
        raise ValueError("handoff directories must not be symlinks")
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / (record["handoff_id"] + ".json")
    if target.is_symlink():
        raise ValueError("Refusing symlinked hand-off target")
    if target.exists():
        existing = json.loads(target.read_text(encoding="utf-8"))
        validate_schema(existing)
        identity_fields = ("handoff_id", "idempotency_key", "producer", "consumer",
                           "handoff_type", "payload_ref", "payload_sha256",
                           "source_state_revision", "evidence_ids", "attempt", "retry_of")
        if any(existing.get(field) != record.get(field) for field in identity_fields):
            raise ValueError("Existing idempotency record differs; refusing to overwrite hand-off")
        print(json.dumps({"created": False, "handoff_id": existing["handoff_id"], "path": str(target)}))
        return
    fd, temporary = tempfile.mkstemp(prefix=target.name + ".", dir=str(target_dir))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(record, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, target)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    print(json.dumps({"created": True, "handoff_id": record["handoff_id"], "path": str(target)}))


def validate_latest(args):
    state_dir = Path(args.state_dir)
    operations_dir = state_dir / "operations"
    directory = state_dir / HANDOFF_DIR
    if state_dir.is_symlink() or operations_dir.is_symlink():
        raise ValueError("state and operations directories must not be symlinks")
    if directory.is_symlink():
        raise ValueError("handoff directory must not be a symlink")
    if not directory.exists():
        raise ValueError("No persisted hand-offs are available")
    candidates = []
    for path in directory.glob("*.json"):
        if path.is_symlink():
            raise ValueError(f"Refusing symlinked hand-off: {path.name}")
        record = json.loads(path.read_text(encoding="utf-8"))
        validate_schema(record)
        if path.name != record["handoff_id"] + ".json":
            raise ValueError(f"Hand-off filename does not match its identity: {path.name}")
        if record["consumer"] == args.consumer and record["handoff_type"] == args.handoff_type:
            candidates.append((record["created_at"], record, path))
    if not candidates:
        raise ValueError(f"No {args.handoff_type} hand-off found for consumer {args.consumer}")
    _, record, path = max(candidates, key=lambda item: (item[0], item[1]["attempt"], item[1]["handoff_id"]))
    now = utc_now()
    created = dt.datetime.fromisoformat(record["created_at"].replace("Z", "+00:00"))
    expires = dt.datetime.fromisoformat(record["expires_at"].replace("Z", "+00:00"))
    if expires <= created:
        raise ValueError(f"Hand-off expiry must follow creation: {record['handoff_id']}")
    if expires <= now:
        raise ValueError(f"Latest matching hand-off expired: {record['handoff_id']}")
    if record["status"] not in ("proposed", "accepted", "completed"):
        raise ValueError(f"Latest matching hand-off is not consumable: {record['status']}")
    expected_producer = getattr(args, "expected_producer", None)
    if expected_producer and record["producer"] != expected_producer:
        raise ValueError("Hand-off producer does not match this consumer's trusted stage")
    payload = safe_file(state_dir, record["payload_ref"])
    if digest(payload) != record["payload_sha256"]:
        raise ValueError(f"Payload digest mismatch: {record['payload_ref']}")
    if args.expected_payload_ref and record["payload_ref"] != args.expected_payload_ref:
        raise ValueError("Hand-off payload reference does not match this consumer's expected input")
    expected_prefix = getattr(args, "expected_payload_prefix", None)
    if expected_prefix and not record["payload_ref"].startswith(expected_prefix):
        raise ValueError("Hand-off payload reference is outside this consumer's expected snapshot namespace")
    available = set(evidence_ids(state_dir))
    missing = set(record["evidence_ids"]) - available
    if missing:
        raise ValueError("Hand-off references missing evidence: " + ", ".join(sorted(missing)))
    if record["authority_ceiling"] not in ("L0_observe", "L1_analyse", "L2_propose"):
        raise ValueError("Unsupported authority ceiling")
    if record["approval_required"]:
        raise ValueError("This stage cannot consume an approval-gated hand-off automatically")
    print(json.dumps({
        "valid": True,
        "handoff_id": record["handoff_id"],
        "producer": record["producer"],
        "consumer": record["consumer"],
        "payload_ref": record["payload_ref"],
        "payload_sha256": record["payload_sha256"],
        "source_state_revision": record["source_state_revision"],
        "evidence_count": len(record["evidence_ids"]),
        "contract_id": record["contract_id"],
        "authority_ceiling": record["authority_ceiling"],
        "handoff_path": str(path),
    }, sort_keys=True))



def write_handoff_record(path, record):
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(record, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def validate_next(args):
    """Select the oldest unconsumed hand-off for this consumer.

    Completed, failed, expired and otherwise terminal records are never
    selected again. The selected record is validated exactly like the
    validate-latest path before it is returned to the caller.
    """
    state_dir = Path(args.state_dir)
    operations_dir = state_dir / "operations"
    directory = state_dir / HANDOFF_DIR
    if state_dir.is_symlink() or operations_dir.is_symlink():
        raise ValueError("state and operations directories must not be symlinks")
    if directory.is_symlink():
        raise ValueError("handoff directory must not be a symlink")
    if not directory.exists():
        print(json.dumps({"valid": True, "has_work": False, "state_changed": False, "reason": "queue_empty"}))
        return

    candidates = []
    for path in directory.glob("*.json"):
        if path.is_symlink():
            raise ValueError(f"Refusing symlinked hand-off: {path.name}")
        record = json.loads(path.read_text(encoding="utf-8"))
        validate_schema(record)
        if path.name != record["handoff_id"] + ".json":
            raise ValueError(f"Hand-off filename does not match its identity: {path.name}")
        if (record["consumer"] == args.consumer
                and record["handoff_type"] == args.handoff_type
                and record["status"] == "proposed"):
            created = dt.datetime.fromisoformat(record["created_at"].replace("Z", "+00:00"))
            expires = dt.datetime.fromisoformat(record["expires_at"].replace("Z", "+00:00"))
            if expires <= created:
                raise ValueError(f"Hand-off expiry must follow creation: {record['handoff_id']}")
            if expires <= utc_now():
                # Expired records are not allowed to block newer work.
                continue
            candidates.append((record["created_at"], record["attempt"], record["handoff_id"], record, path))

    if not candidates:
        print(json.dumps({"valid": True, "has_work": False, "reason": "queue_empty"}))
        return

    _, _, _, record, path = min(candidates, key=lambda item: item[:3])
    now = utc_now()
    created = dt.datetime.fromisoformat(record["created_at"].replace("Z", "+00:00"))
    expires = dt.datetime.fromisoformat(record["expires_at"].replace("Z", "+00:00"))
    if expires <= created:
        raise ValueError(f"Hand-off expiry must follow creation: {record['handoff_id']}")
    if expires <= now:
        raise ValueError(f"Oldest pending hand-off expired: {record['handoff_id']}")
    expected_producer = getattr(args, "expected_producer", None)
    if expected_producer and record["producer"] != expected_producer:
        raise ValueError("Hand-off producer does not match this consumer's trusted stage")
    payload = safe_file(state_dir, record["payload_ref"])
    if digest(payload) != record["payload_sha256"]:
        raise ValueError(f"Payload digest mismatch: {record['payload_ref']}")
    if args.expected_payload_ref and record["payload_ref"] != args.expected_payload_ref:
        raise ValueError("Hand-off payload reference does not match this consumer's expected input")
    expected_prefix = getattr(args, "expected_payload_prefix", None)
    if expected_prefix and not record["payload_ref"].startswith(expected_prefix):
        raise ValueError("Hand-off payload reference is outside this consumer's expected snapshot namespace")
    available = set(evidence_ids(state_dir))
    missing = set(record["evidence_ids"]) - available
    if missing:
        raise ValueError("Hand-off references missing evidence: " + ", ".join(sorted(missing)))
    if record["authority_ceiling"] not in ("L0_observe", "L1_analyse", "L2_propose"):
        raise ValueError("Unsupported authority ceiling")
    if record["approval_required"]:
        raise ValueError("This stage cannot consume an approval-gated hand-off automatically")
    print(json.dumps({
        "valid": True,
        "has_work": True,
        "handoff_id": record["handoff_id"],
        "producer": record["producer"],
        "consumer": record["consumer"],
        "payload_ref": record["payload_ref"],
        "payload_sha256": record["payload_sha256"],
        "source_state_revision": record["source_state_revision"],
        "evidence_count": len(record["evidence_ids"]),
        "contract_id": record["contract_id"],
        "authority_ceiling": record["authority_ceiling"],
        "handoff_path": str(path),
    }, sort_keys=True))


def claim_next(args):
    """Claim the oldest eligible hand-off with a bounded, expiring lease."""
    state_dir = Path(args.state_dir)
    operations_dir = state_dir / "operations"
    directory = state_dir / HANDOFF_DIR
    if state_dir.is_symlink() or operations_dir.is_symlink() or directory.is_symlink():
        raise ValueError("state and handoff directories must not be symlinks")
    if not directory.exists():
        print(json.dumps({"valid": True, "has_work": False, "state_changed": False, "reason": "queue_empty"}))
        return
    now = utc_now()
    candidates = []
    for path in directory.glob("*.json"):
        if path.is_symlink():
            raise ValueError(f"Refusing symlinked hand-off: {path.name}")
        record = json.loads(path.read_text(encoding="utf-8"))
        validate_schema(record)
        if path.name != record["handoff_id"] + ".json":
            raise ValueError(f"Hand-off filename does not match its identity: {path.name}")
        if record["consumer"] != args.consumer or record["handoff_type"] != args.handoff_type:
            continue
        if record["status"] == "proposed":
            eligible = True
        elif record["status"] == "accepted":
            lease_expiry = record.get("lease_expires_at")
            if lease_expiry:
                eligible = dt.datetime.fromisoformat(lease_expiry.replace("Z", "+00:00")) <= now
            else:
                last_update = record.get("updated_at", record["created_at"])
                updated = dt.datetime.fromisoformat(last_update.replace("Z", "+00:00"))
                eligible = updated + dt.timedelta(minutes=60) <= now
        else:
            eligible = False
        if not eligible:
            continue
        created = dt.datetime.fromisoformat(record["created_at"].replace("Z", "+00:00"))
        expires = dt.datetime.fromisoformat(record["expires_at"].replace("Z", "+00:00"))
        if expires <= created:
            raise ValueError(f"Hand-off expiry must follow creation: {record['handoff_id']}")
        if expires <= now:
            continue
        candidates.append((record["created_at"], record["attempt"], record["handoff_id"], record, path))
    if not candidates:
        print(json.dumps({"valid": True, "has_work": False, "state_changed": False, "reason": "queue_empty_or_leased"}))
        return
    _, _, _, record, path = min(candidates, key=lambda item: item[:3])
    if getattr(args, "expected_producer", None) and record["producer"] != args.expected_producer:
        raise ValueError("Hand-off producer does not match this consumer's trusted stage")
    payload = safe_file(state_dir, record["payload_ref"])
    if digest(payload) != record["payload_sha256"]:
        raise ValueError(f"Payload digest mismatch: {record['payload_ref']}")
    if args.expected_payload_ref and record["payload_ref"] != args.expected_payload_ref:
        raise ValueError("Hand-off payload reference does not match this consumer's expected input")
    expected_prefix = getattr(args, "expected_payload_prefix", None)
    if expected_prefix and not record["payload_ref"].startswith(expected_prefix):
        raise ValueError("Hand-off payload reference is outside this consumer's expected snapshot namespace")
    available = set(evidence_ids(state_dir))
    missing = set(record["evidence_ids"]) - available
    if missing:
        raise ValueError("Hand-off references missing evidence: " + ", ".join(sorted(missing)))
    if record["authority_ceiling"] not in ("L0_observe", "L1_analyse", "L2_propose"):
        raise ValueError("Unsupported authority ceiling")
    if record["approval_required"]:
        raise ValueError("This stage cannot consume an approval-gated hand-off automatically")
    if not args.lease_owner or len(args.lease_owner) > 128:
        raise ValueError("lease_owner must contain 1 to 128 characters")
    if args.lease_seconds < 60 or args.lease_seconds > 3600:
        raise ValueError("lease_seconds must be between 60 and 3600")
    generation = int(record.get("lease_generation", 0)) + 1
    if generation > 3:
        record["status"] = "failed"
        record["failure_code"] = "timeout"
        record["updated_at"] = timestamp(now)
        validate_schema(record)
        write_handoff_record(path, record)
        print(json.dumps({"valid": True, "has_work": False, "state_changed": True, "reason": "lease_attempt_limit_reached",
                          "handoff_id": record["handoff_id"], "lease_generation": 3}))
        return
    record["status"] = "accepted"
    record["lease_owner"] = args.lease_owner
    record["lease_expires_at"] = timestamp(now + dt.timedelta(seconds=args.lease_seconds))
    record["lease_generation"] = generation
    record["updated_at"] = timestamp(now)
    validate_schema(record)
    write_handoff_record(path, record)
    print(json.dumps({
        "valid": True, "has_work": True, "state_changed": True, "handoff_id": record["handoff_id"],
        "producer": record["producer"], "consumer": record["consumer"],
        "payload_ref": record["payload_ref"], "payload_sha256": record["payload_sha256"],
        "source_state_revision": record["source_state_revision"],
        "evidence_count": len(record["evidence_ids"]), "contract_id": record["contract_id"],
        "authority_ceiling": record["authority_ceiling"], "handoff_path": str(path),
        "lease_owner": args.lease_owner, "lease_generation": generation,
        "lease_expires_at": record["lease_expires_at"],
    }, sort_keys=True))


def queue_stats(args):
    """Report durable queue depth and age without exposing payload contents."""
    state_dir = Path(args.state_dir)
    operations_dir = state_dir / "operations"
    directory = state_dir / HANDOFF_DIR
    if state_dir.is_symlink() or operations_dir.is_symlink() or directory.is_symlink():
        raise ValueError("state and handoff directories must not be symlinks")
    now = utc_now()
    counts = {}
    pending_ages = []
    total = 0
    if directory.exists():
        for path in sorted(directory.glob("*.json")):
            if path.is_symlink():
                raise ValueError(f"Refusing symlinked hand-off: {path.name}")
            record = json.loads(path.read_text(encoding="utf-8"))
            validate_schema(record)
            if path.name != record["handoff_id"] + ".json":
                raise ValueError(f"Hand-off filename does not match its identity: {path.name}")
            total += 1
            key = f'{record["consumer"]}:{record["handoff_type"]}:{record["status"]}'
            counts[key] = counts.get(key, 0) + 1
            if record["status"] == "proposed":
                expires = dt.datetime.fromisoformat(record["expires_at"].replace("Z", "+00:00"))
                created = dt.datetime.fromisoformat(record["created_at"].replace("Z", "+00:00"))
                if expires <= now:
                    counts["expired_proposed"] = counts.get("expired_proposed", 0) + 1
                else:
                    pending_ages.append(max(0, int((now - created).total_seconds())))
    result = {
        "valid": True,
        "total_records": total,
        "counts": dict(sorted(counts.items())),
        "pending_count": len(pending_ages),
        "oldest_pending_age_seconds": max(pending_ages) if pending_ages else None,
        "observed_at": timestamp(now),
    }
    print(json.dumps(result, sort_keys=True))

def transition_handoff(args):
    state_dir = Path(args.state_dir)
    if state_dir.is_symlink():
        raise ValueError("state directory must not be a symlink")
    if "/" in args.handoff_id or "\\" in args.handoff_id or args.handoff_id in (".", ".."):
        raise ValueError("handoff_id must be a hand-off identifier")
    operations_dir = state_dir / "operations"
    directory = state_dir / HANDOFF_DIR
    if operations_dir.is_symlink() or directory.is_symlink():
        raise ValueError("handoff directories must not be symlinks")
    path = directory / (args.handoff_id + ".json")
    if path.is_symlink() or not path.is_file():
        raise ValueError("handoff_id does not identify a persisted hand-off")
    record = json.loads(path.read_text(encoding="utf-8"))
    validate_schema(record)
    if record["status"] != args.expected_status:
        raise ValueError(f"Stale hand-off status: expected {args.expected_status}, found {record['status']}")
    if record["status"] == "accepted" and args.to_status in ("completed", "failed"):
        lease_expiry = record.get("lease_expires_at")
        if not lease_expiry:
            raise ValueError("Accepted hand-off has no active lease; reclaim it before completing")
        if record.get("lease_owner") != args.lease_owner:
            raise ValueError("Lease owner mismatch; stale worker cannot transition this hand-off")
        if record.get("lease_generation") != args.lease_generation:
            raise ValueError("Lease generation mismatch; stale worker cannot transition this hand-off")
        if dt.datetime.fromisoformat(lease_expiry.replace("Z", "+00:00")) <= utc_now():
            raise ValueError("Lease expired; stale worker cannot transition this hand-off")
    allowed = {
        "proposed": {"accepted", "rejected", "failed", "cancelled", "expired"},
        "accepted": {"completed", "failed", "cancelled", "expired"},
    }
    if args.to_status not in allowed.get(record["status"], set()):
        raise ValueError(f"Invalid hand-off transition: {record['status']} -> {args.to_status}")
    now = utc_now()
    expires = dt.datetime.fromisoformat(record["expires_at"].replace("Z", "+00:00"))
    if args.to_status == "expired" and expires > now:
        raise ValueError("cannot mark a hand-off expired before its expiry time")
    if args.to_status == "failed" and not args.failure_code:
        raise ValueError("failure_code is required when marking a hand-off failed")
    if args.to_status != "failed" and args.failure_code:
        raise ValueError("failure_code is only valid for a failed hand-off")
    updated = dict(record)
    updated["status"] = args.to_status
    updated["updated_at"] = timestamp(now)
    if args.to_status == "failed":
        updated["failure_code"] = args.failure_code
    if args.to_status == "completed":
        updated["completed_at"] = timestamp(now)
    validate_schema(updated)
    write_handoff_record(path, updated)
    print(json.dumps({"handoff_id": args.handoff_id, "from_status": args.expected_status, "status": args.to_status}))


def parser():
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create")
    create.add_argument("--state-dir", required=True)
    create.add_argument("--handoff-type", required=True, choices=("evidence", "analysis", "knowledge"))
    create.add_argument("--producer", required=True)
    create.add_argument("--consumer", required=True)
    create.add_argument("--payload-ref", required=True)
    create.add_argument("--source-state-revision", required=True)
    create.add_argument("--correlation-id", required=True)
    create.add_argument("--ttl-hours", type=int, default=36)
    create.add_argument("--attempt", type=int, default=1)
    create.add_argument("--retry-of")
    create.add_argument("--include-all-evidence", action="store_true")
    create.add_argument("--snapshot-payload", action="store_true", help="Store a content-addressed immutable payload snapshot")
    create.set_defaults(func=create_handoff)
    transition = commands.add_parser("transition")
    transition.add_argument("--state-dir", required=True)
    transition.add_argument("--handoff-id", required=True)
    transition.add_argument("--expected-status", required=True, choices=("proposed", "accepted"))
    transition.add_argument("--to-status", required=True, choices=("accepted", "rejected", "failed", "cancelled", "expired", "completed"))
    transition.add_argument("--failure-code", choices=("validation_failed", "source_unavailable", "stale_state", "timeout", "consumer_error", "cancelled", "unknown"))
    transition.add_argument("--lease-owner")
    transition.add_argument("--lease-generation", type=int)
    transition.set_defaults(func=transition_handoff)
    validate = commands.add_parser("validate-latest")
    validate.add_argument("--state-dir", required=True)
    validate.add_argument("--consumer", required=True)
    validate.add_argument("--handoff-type", required=True, choices=("evidence", "analysis", "knowledge"))
    validate.add_argument("--expected-payload-ref")
    validate.add_argument("--expected-payload-prefix")
    validate.add_argument("--expected-producer")
    validate.set_defaults(func=validate_latest)
    stats = commands.add_parser("queue-stats")
    stats.add_argument("--state-dir", required=True)
    stats.set_defaults(func=queue_stats)
    next_item = commands.add_parser("validate-next")
    next_item.add_argument("--state-dir", required=True)
    next_item.add_argument("--consumer", required=True)
    next_item.add_argument("--handoff-type", required=True, choices=("evidence", "analysis", "knowledge"))
    next_item.add_argument("--expected-payload-ref")
    next_item.add_argument("--expected-payload-prefix")
    next_item.add_argument("--expected-producer")
    next_item.set_defaults(func=validate_next)
    claim = commands.add_parser("claim-next")
    claim.add_argument("--state-dir", required=True)
    claim.add_argument("--consumer", required=True)
    claim.add_argument("--handoff-type", required=True, choices=("evidence", "analysis", "knowledge"))
    claim.add_argument("--expected-payload-ref")
    claim.add_argument("--expected-payload-prefix")
    claim.add_argument("--expected-producer")
    claim.add_argument("--lease-owner", required=True)
    claim.add_argument("--lease-seconds", type=int, default=3600)
    claim.set_defaults(func=claim_next)
    return root


if __name__ == "__main__":
    arguments = parser().parse_args()
    arguments.func(arguments)

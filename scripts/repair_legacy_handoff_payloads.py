#!/usr/bin/env python3
"""Recover legacy hand-off payloads from their original encrypted run artifacts.

The migration is fail-closed: no private-state file is changed unless the
artifact's source revision, hand-off identity, and SHA-256 match the existing
private record.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import tarfile
import tempfile
from pathlib import Path, PurePosixPath

import engineering_handoffs as handoffs


MIGRATIONS = (
    {
        "run_id": "51559933244",
        "handoff_id": "handoff-58cd09e6f64e478095a195dcc2b1c06b",
        "source_revision": "da5fd685c54e5bbcd4808ead16c64111118c9264",
        "sha256": "7e40236140c289ca61b9d51e3d53ee05c4361d2c3e5408891d5a7eed0a98cc21",
    },
    {
        "run_id": "51597218483",
        "handoff_id": "handoff-b3a92c0bccbd0363b77c2f636fda773b",
        "source_revision": "99a0682735c1b6620c31efbb9fe7a96aaf22f90e",
        "sha256": "0235e2fb13052647c1f5c544f11dd96a2657656caf6a6b7354d8abd5af2efa5e",
    },
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def normalized_member_name(name: str) -> str:
    path = PurePosixPath(name)
    if path.is_absolute() or any(part == ".." for part in path.parts):
        raise ValueError(f"Unsafe archive member path: {name}")
    parts = [part for part in path.parts if part not in ("", ".")]
    return PurePosixPath(*parts).as_posix() if parts else ""


def read_tar_members(archive_bytes: bytes, wanted: set[str]) -> dict[str, bytes]:
    found: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:gz") as archive:
        for member in archive.getmembers():
            name = normalized_member_name(member.name)
            if not name:
                continue
            if member.issym() or member.islnk() or not (member.isfile() or member.isdir()):
                raise ValueError(f"Unsupported archive entry type: {member.name}")
            if member.isdir() or name not in wanted:
                continue
            if name in found:
                raise ValueError(f"Duplicate archive member: {name}")
            stream = archive.extractfile(member)
            if stream is None:
                raise ValueError(f"Could not read archive member: {name}")
            found[name] = stream.read()
    missing = wanted - set(found)
    if missing:
        raise ValueError("Archive is missing required members: " + ", ".join(sorted(missing)))
    return found


def read_original_snapshot(transfer_archive: Path, migration: dict[str, str]) -> bytes:
    outer = read_tar_members(
        transfer_archive.read_bytes(),
        {"state-base-revision.txt", "ingestion-state.tar.gz"},
    )
    source_revision = outer["state-base-revision.txt"].decode("utf-8").strip()
    if source_revision != migration["source_revision"]:
        raise ValueError(
            f"Run {migration['run_id']} source revision does not match the hand-off record"
        )
    handoff_path = f"operations/handoffs/{migration['handoff_id']}.json"
    inner = read_tar_members(
        outer["ingestion-state.tar.gz"],
        {"events.jsonl", handoff_path},
    )
    artifact_record = json.loads(inner[handoff_path].decode("utf-8"))
    if artifact_record.get("handoff_id") != migration["handoff_id"]:
        raise ValueError(f"Run {migration['run_id']} contains a different hand-off identity")
    if artifact_record.get("source_state_revision") != source_revision:
        raise ValueError(f"Run {migration['run_id']} hand-off revision is inconsistent")
    if artifact_record.get("payload_ref") != "events.jsonl":
        raise ValueError(f"Run {migration['run_id']} hand-off does not reference events.jsonl")
    if artifact_record.get("payload_sha256") != migration["sha256"]:
        raise ValueError(f"Run {migration['run_id']} artifact hand-off digest is inconsistent")
    actual = sha256_bytes(inner["events.jsonl"])
    if actual != migration["sha256"]:
        raise ValueError(
            f"Run {migration['run_id']} original payload digest verification failed"
        )
    return inner["events.jsonl"]


def atomic_write(path: Path, data: bytes) -> None:
    if path.parent.is_symlink() or path.is_symlink():
        raise ValueError(f"Refusing symlinked recovery target: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def repair_one(state_dir: Path, artifact_root: Path, migration: dict[str, str]) -> dict[str, str]:
    run_id = migration["run_id"]
    transfer_archive = artifact_root / run_id / "transfer.tar.gz"
    payload = read_original_snapshot(transfer_archive, migration)
    payload_digest = sha256_bytes(payload)

    operations = state_dir / "operations"
    handoff_dir = operations / "handoffs"
    payload_dir = operations / "payloads"
    if state_dir.is_symlink() or operations.is_symlink() or handoff_dir.is_symlink():
        raise ValueError("Private state and hand-off directories must not be symlinks")
    if payload_dir.is_symlink():
        raise ValueError("Payload snapshot directory must not be a symlink")

    record_path = handoff_dir / f"{migration['handoff_id']}.json"
    if record_path.is_symlink() or not record_path.is_file():
        raise ValueError(f"Missing private hand-off record: {migration['handoff_id']}")
    record = json.loads(record_path.read_text(encoding="utf-8"))
    handoffs.validate_schema(record)
    expected_fields = {
        "handoff_id": migration["handoff_id"],
        "source_state_revision": migration["source_revision"],
        "payload_sha256": migration["sha256"],
    }
    for field, expected in expected_fields.items():
        if record.get(field) != expected:
            raise ValueError(f"Private hand-off {migration['handoff_id']} has unexpected {field}")
    relative = f"operations/payloads/events-{payload_digest}.jsonl"
    if record.get("payload_ref") not in {"events.jsonl", relative}:
        raise ValueError(f"Private hand-off {migration['handoff_id']} has an unexpected payload path")

    target = state_dir / relative
    if target.exists():
        if target.is_symlink() or not target.is_file() or handoffs.digest(target) != payload_digest:
            raise ValueError(f"Existing immutable payload snapshot is invalid: {relative}")
    else:
        atomic_write(target, payload)
    if handoffs.digest(target) != payload_digest:
        raise ValueError(f"Recovered payload verification failed: {relative}")

    if record.get("payload_ref") != relative:
        record["payload_ref"] = relative
        atomic_write(
            record_path,
            (json.dumps(record, indent=2, sort_keys=True) + "\n").encode("utf-8"),
        )

    return {
        "run_id": run_id,
        "handoff_id": migration["handoff_id"],
        "payload_ref": relative,
        "sha256": payload_digest,
    }


def verify_all_handoffs(state_dir: Path) -> int:
    directory = state_dir / "operations" / "handoffs"
    if directory.is_symlink():
        raise ValueError("Hand-off directory must not be a symlink")
    evidence = set(handoffs.evidence_ids(state_dir))
    records = sorted(directory.glob("*.json"))
    for path in records:
        if path.is_symlink():
            raise ValueError(f"Refusing symlinked hand-off: {path.name}")
        record = json.loads(path.read_text(encoding="utf-8"))
        handoffs.validate_schema(record)
        if path.name != record["handoff_id"] + ".json":
            raise ValueError(f"Hand-off filename does not match identity: {path.name}")
        payload = handoffs.safe_file(state_dir, record["payload_ref"])
        if handoffs.digest(payload) != record["payload_sha256"]:
            raise ValueError(f"Payload digest mismatch remains: {record['handoff_id']}")
        if set(record["evidence_ids"]) - evidence:
            raise ValueError(f"Missing evidence reference remains: {record['handoff_id']}")
    return len(records)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state-dir", required=True, type=Path)
    parser.add_argument("--artifact-root", required=True, type=Path)
    args = parser.parse_args()

    state_dir = args.state_dir
    if not state_dir.is_dir():
        raise SystemExit("Private state directory does not exist")
    results = [
        repair_one(state_dir, args.artifact_root, migration)
        for migration in MIGRATIONS
    ]
    validated = verify_all_handoffs(state_dir)
    print(json.dumps({
        "recovered": results,
        "validated_handoff_count": validated,
        "status": "healthy",
    }, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

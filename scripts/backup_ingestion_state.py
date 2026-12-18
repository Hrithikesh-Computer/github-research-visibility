#!/usr/bin/env python3
"""Create and verify private, checksum-manifested backups of local ingestion state."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import tarfile
import tempfile
from datetime import datetime, timezone

EXCLUDED_PARTS = {".git", "__pycache__", ".pytest_cache"}
MANIFEST_NAME = "BACKUP-MANIFEST.json"


def files_to_backup(source: Path):
    for path in sorted(source.rglob("*")):
        rel = path.relative_to(source)
        if any(part in EXCLUDED_PARTS for part in rel.parts):
            continue
        if path.is_symlink():
            raise ValueError(f"Symlinks are not allowed in backup input: {rel}")
        if path.is_file():
            yield path, rel


def create_backup(source: str | Path, destination: str | Path) -> dict:
    src = Path(source).resolve()
    dest = Path(destination).resolve()
    if not src.is_dir():
        raise ValueError("source must be an existing directory")
    if dest == src or src in dest.parents:
        raise ValueError("backup destination must be outside the source directory")
    dest.parent.mkdir(parents=True, exist_ok=True)
    entries = []
    with tempfile.NamedTemporaryFile(dir=dest.parent, suffix=".tmp", delete=False) as tmp:
        temp_path = Path(tmp.name)
    try:
        with tarfile.open(temp_path, "w:gz") as archive:
            for path, rel in files_to_backup(src):
                data = path.read_bytes()
                entries.append({"path": rel.as_posix(), "size": len(data),
                                "sha256": hashlib.sha256(data).hexdigest()})
                archive.add(path, arcname=rel.as_posix(), recursive=False)
            manifest = {
                "schema_version": 1,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "file_count": len(entries),
                "files": entries,
            }
            info = tarfile.TarInfo(MANIFEST_NAME)
            payload = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
            info.size = len(payload)
            import io
            archive.addfile(info, io.BytesIO(payload))
        os.replace(temp_path, dest)
    finally:
        if temp_path.exists():
            temp_path.unlink()
    return manifest


def verify_backup(archive_path: str | Path) -> dict:
    with tarfile.open(archive_path, "r:gz") as archive:
        members = archive.getmembers()
        names = [m.name for m in members]
        if len(names) != len(set(names)):
            raise ValueError("backup contains duplicate archive paths")
        for member in members:
            p = PurePosixPath(member.name)
            if p.is_absolute() or ".." in p.parts or not (member.isfile()):
                raise ValueError(f"unsafe archive member: {member.name}")
        manifest_member = archive.getmember(MANIFEST_NAME)
        manifest = json.load(archive.extractfile(manifest_member))
        expected = {row["path"]: row for row in manifest["files"]}
        actual = {m.name: m for m in members if m.name != MANIFEST_NAME}
        if set(expected) != set(actual):
            raise ValueError("backup file list does not match manifest")
        for name, row in expected.items():
            stream = archive.extractfile(actual[name])
            digest = hashlib.sha256(stream.read()).hexdigest()
            if digest != row["sha256"] or actual[name].size != row["size"]:
                raise ValueError(f"checksum or size mismatch: {name}")
        return {"verified": True, "file_count": len(expected), "manifest": manifest}


def restore_backup(archive_path: str | Path, destination: str | Path) -> dict:
    result = verify_backup(archive_path)
    dest = Path(destination).resolve()
    if dest.exists() and any(dest.iterdir()):
        raise ValueError("restore destination must be empty")
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive_path, "r:gz") as archive:
        for member in archive.getmembers():
            if member.name == MANIFEST_NAME:
                continue
            target = (dest / PurePosixPath(member.name)).resolve()
            if dest not in target.parents:
                raise ValueError(f"restore path escapes destination: {member.name}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(member) as source, target.open("wb") as output:
                output.write(source.read())
    return {"restored": True, "file_count": result["file_count"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create")
    create.add_argument("--source", required=True)
    create.add_argument("--output", required=True)
    verify = sub.add_parser("verify")
    verify.add_argument("--archive", required=True)
    restore = sub.add_parser("restore")
    restore.add_argument("--archive", required=True)
    restore.add_argument("--destination", required=True)
    args = parser.parse_args()
    if args.command == "create":
        result = create_backup(args.source, args.output)
    elif args.command == "verify":
        result = verify_backup(args.archive)
    else:
        result = restore_backup(args.archive, args.destination)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

"""Versioned, validated JSON; metadata is never silently treated as empty."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import tempfile

from .errors import AppError
from .paths import no_symlinks, plain_file, relative_file, snapshot_id

VERSION = 1
MANIFEST_VERSION = 2


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def parse_time(value: str) -> datetime:
    """Parse an offset-aware metadata timestamp for comparison in UTC."""
    try:
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None:
            raise ValueError("timezone missing")
        return stamp.astimezone(timezone.utc)
    except (ValueError, TypeError, OverflowError) as exc:
        raise AppError(f"Invalid recorded creation time: {value!r}") from exc


def read_json(path: Path) -> dict:
    """Read metadata from a regular file and reject non-object JSON."""
    try:
        plain_file(path)
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("expected an object")
        return data
    except (OSError, ValueError) as exc:
        raise AppError(f"Invalid or unreadable metadata {path}: {exc}") from exc


def atomic_json(path: Path, data: dict, *, replace=True) -> None:
    """Publish a complete JSON file, optionally refusing an existing target."""
    no_symlinks(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".json-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            json.dump(data, stream, indent=2, ensure_ascii=True, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        if replace:
            os.replace(temporary, path)
        else:
            # Link atomically: initial setup cannot replace a config that appeared mid-prompt.
            os.link(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def manifest(kind: str, source: Path, files: dict, **extra) -> dict:
    """Build a versioned baseline or snapshot record for a single source."""
    return {
        "version": MANIFEST_VERSION,
        "kind": kind,
        "source": str(source),
        "created_at": utc_now(),
        "files": files,
        **extra,
    }


def validate(data: dict, kind: str, source: Path) -> dict:
    """Check stored file records before using them for comparisons or recovery."""
    version = data.get("version")
    if type(version) is not int or version not in (VERSION, MANIFEST_VERSION) or data.get("kind") != kind:
        raise AppError(f"Invalid {kind} manifest version or kind; expected version 1 or {MANIFEST_VERSION}.")
    if data.get("source") != str(source):
        raise AppError(f"The {kind} manifest belongs to a different source directory.")
    parse_time(data.get("created_at"))
    files = data.get("files")
    if not isinstance(files, dict):
        raise AppError(f"Invalid {kind} manifest: files must be an object.")
    for path, record in files.items():
        relative_file(path)
        digest = record.get("sha256") if isinstance(record, dict) else None
        if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise AppError(f"Invalid digest in {kind} manifest: {path}")
        if type(record.get("mode")) is not int or not 0 <= record["mode"] <= 0o777:
            raise AppError(f"Invalid ordinary permission bits in {kind} manifest: {path}")
        # Version 1 repositories remain usable. New manifests always record size.
        if version == MANIFEST_VERSION or "size" in record:
            if type(record.get("size")) is not int or record["size"] < 0:
                raise AppError(f"Invalid file size in {kind} manifest: {path}")
    if kind == "snapshot":
        snapshot_id(data.get("id"))
        if data.get("verified") is not True:
            raise AppError("Snapshot is missing its verification marker.")
    return data

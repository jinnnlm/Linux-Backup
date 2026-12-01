"""Stable operation locks and durable relocation records outside user storage."""
from contextlib import contextmanager
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import stat
import tempfile

from .errors import AppError, RepositoryBusy
from .manifests import read_json
from .paths import disjoint, no_symlinks, plain_file

LOCK = ".operations.lock"
PENDING = "relocation-pending.json"
HISTORY = "relocations.json"
STORAGE_KEYS = ("repository_dir", "restore_dir")


@contextmanager
def operation_lock(root, *, exclusive=False):
    """Take the outer lock before catalog/config or repository locks."""
    import fcntl

    no_symlinks(root)
    root.mkdir(parents=True, exist_ok=True)
    path = root / LOCK
    no_symlinks(path)
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise AppError(f"Expected a regular operation lock: {path}")
        try:
            mode = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
            fcntl.flock(fd, mode | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RepositoryBusy("Backup operations or storage relocation are busy. Retry shortly.") from exc
        yield
    finally:
        os.close(fd)


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def file_text(path, *, optional=False):
    no_symlinks(path)
    if optional and not path.exists():
        return None
    plain_file(path)
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeError as exc:
        raise AppError(f"Invalid UTF-8 in {path}.") from exc


def json_text(data):
    return json.dumps(data, ensure_ascii=True, indent=2) + "\n"


def durable_text(path, content):
    """Sync complete metadata and its atomic publication, retaining file mode."""
    no_symlinks(path)
    mode = 0o600
    if path.exists():
        plain_file(path)
        mode = stat.S_IMODE(path.stat().st_mode)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}-")
    try:
        with os.fdopen(fd, "wb") as output:
            os.fchmod(output.fileno(), mode)
            output.write(content.encode("utf-8"))
            output.flush()
            os.fsync(output.fileno())
        os.replace(name, path)
        sync_directory(path.parent)
    finally:
        Path(name).unlink(missing_ok=True)


def durable_remove(path):
    path.unlink()
    sync_directory(path.parent)


def canonical_path(value, *, optional=False):
    if optional and value is None:
        return None
    if (not isinstance(value, str) or "\0" in value or not value.startswith("/")
            or value.startswith("//") or value == "/" or os.path.normpath(value) != value):
        raise AppError(f"Invalid path in relocation records: {value!r}")
    return Path(value)


@dataclass(frozen=True)
class Relocation:
    txn: str
    identity: str
    key: str
    old: Path | None
    new: Path

    @classmethod
    def read(cls, raw):
        if not isinstance(raw, dict):
            raise AppError("Expected a relocation record.")
        txn, identity, key = (raw.get(k) for k in ("txn", "id", "key"))
        if (not isinstance(txn, str) or not re.fullmatch("[a-f0-9]{32}", txn)
                or not isinstance(identity, str) or not re.fullmatch("default|[a-f0-9]{12}", identity)
                or key not in STORAGE_KEYS):
            raise AppError("Invalid transaction, profile, or storage type in relocation records.")
        old = canonical_path(raw.get("old"), optional=key == "restore_dir")
        new = canonical_path(raw.get("new"))
        if old is not None and not disjoint(old, new):
            raise AppError("Relocation records contain overlapping old and new paths.")
        return cls(txn, identity, key, old, new)

    def record(self):
        return {"txn": self.txn, "id": self.identity, "key": self.key,
                "old": str(self.old) if self.old is not None else None, "new": str(self.new)}

    def recovery_message(self):
        return (f"Pending storage relocation for profile [{self.identity}] from {self.old or 'unconfigured'} "
                f"to {self.new}. Keep both paths and the journal intact. Make the original storage, "
                "settings, and their parent directories accessible, then retry. "
                "If a path contains an unexpected directory or settings were edited, see docs/DEMO.md.")


def _state_file(path):
    no_symlinks(path)
    if not path.exists():
        return None
    return read_json(path)


def pending_record(root):
    raw = _state_file(root / PENDING)
    if raw is None:
        return None
    if type(raw.get("version")) is not int or raw["version"] != 1 or raw.get("phase") not in ("prepared", "committed"):
        raise AppError(f"Invalid relocation journal: {root / PENDING}. Preserve it and see docs/DEMO.md.")
    return raw, Relocation.read(raw.get("move"))


def relocation_history(root):
    raw = _state_file(root / HISTORY)
    if raw is None:
        return []
    if type(raw.get("version")) is not int or raw["version"] != 1 or not isinstance(raw.get("moves"), list):
        raise AppError(f"Invalid relocation history: {root / HISTORY}. Preserve it and see docs/DEMO.md.")
    moves = [Relocation.read(item) for item in raw["moves"]]
    if len({move.txn for move in moves}) != len(moves):
        raise AppError(f"Duplicate transactions in relocation history: {root / HISTORY}.")
    return moves


def check_paths(root, *paths, identity=None, changing_settings=False):
    """Fence pending directories and retain old-path protection after later moves."""
    pending = pending_record(root)
    if pending is not None:
        _, move = pending
        if (changing_settings or identity == move.identity
                or any(path is not None and reserved is not None and not disjoint(path, reserved)
                       for path in paths for reserved in (move.old, move.new))):
            raise AppError(move.recovery_message())
    history = relocation_history(root)
    for position, move in enumerate(history):
        if move.old is not None and any(path is not None and not disjoint(path, move.old) for path in paths):
            latest = move
            for following in history[position + 1:]:
                if (following.identity, following.key, following.old) == (latest.identity, latest.key, latest.new):
                    latest = following
            raise AppError(f"Retired storage path {move.old} for profile [{move.identity}] (now {latest.new}). "
                           "Update the configuration or output path, or run with the stable --profile ID.")

"""Repository identity, completed manifests, advisory locking, and attempt log."""
from contextlib import contextmanager
from collections import deque
import json
import os
import sys
import uuid

from .errors import AppError, BaselineMissing, RepositoryBusy
from .manifests import VERSION, atomic_json, parse_time, read_json, utc_now, validate
from .paths import no_symlinks, plain_file, snapshot_id


def require_linux():
    """Reject operations that need Linux while allowing portable help and tests."""
    if not sys.platform.startswith("linux"):
        raise AppError("Run this command in Linux, such as Kali in VMware.")


class Repository:
    def __init__(self, config):
        self.config = config
        self.root = config.repository_dir
        self.baseline_path = self.root / "baseline.json"
        self.snapshots_dir = self.root / "snapshots"

    def check_identity(self):
        """Require a repository to belong to this config's canonical source."""
        no_symlinks(self.root)
        marker = self.root / "repository.json"
        if not self.root.exists():
            return
        if not marker.exists():
            # An empty directory is fine; never adopt another repository's data.
            if any(p.name != ".lock" for p in self.root.iterdir()):
                raise AppError("Repository identity is missing. Choose an empty repository or recover repository.json.")
            return
        data = read_json(marker)
        if (type(data.get("version")) is not int or data["version"] != VERSION
                or data.get("source") != str(self.config.source_dir)):
            raise AppError("Repository belongs to a different source or has an invalid version.")

    @contextmanager
    def lock(self):
        """Hold the repository's nonblocking writer lock for the whole operation."""
        require_linux()
        import fcntl  # Import here so help also works outside Linux.
        no_symlinks(self.root)
        self.root.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(self.root / ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        try:
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RepositoryBusy("Repository is busy with another operation. Wait for it to finish and retry.") from exc
            self.check_identity()
            if not (self.root / "repository.json").exists():
                atomic_json(self.root / "repository.json", {"version": VERSION, "source": str(self.config.source_dir)})
            yield
        finally:
            os.close(descriptor)  # Closing also releases flock, including on error.

    def baseline(self):
        """Read the separately approved baseline and validate its source."""
        self.check_identity()
        no_symlinks(self.baseline_path)
        if not self.baseline_path.exists():
            raise BaselineMissing("No trusted baseline. Run baseline or choose Create Baseline in the menu.")
        return validate(read_json(self.baseline_path), "baseline", self.config.source_dir)

    def snapshots(self):
        """List verified manifests newest-first, independently of staging."""
        self.check_identity()
        no_symlinks(self.snapshots_dir)
        if not self.snapshots_dir.exists():
            return []
        snapshots = []
        for folder in self.snapshots_dir.iterdir():
            no_symlinks(folder)
            if not folder.is_dir():
                raise AppError(f"Unexpected item in completed snapshots: {folder}")
            data = self.snapshot(folder.name)
            snapshots.append(data)
        # IDs and filesystem mtimes do not decide which approved version is newest.
        return sorted(snapshots, key=lambda m: (parse_time(m["created_at"]), m["id"]), reverse=True)

    def snapshot(self, identity):
        """Validate the requested ID, its manifest, and its data directory."""
        self.check_identity()
        folder = self.snapshots_dir / snapshot_id(identity)
        no_symlinks(folder)
        data = validate(read_json(folder / "manifest.json"), "snapshot", self.config.source_dir)
        if data["id"] != identity:
            raise AppError("Snapshot manifest ID does not match its directory.")
        no_symlinks(folder / "data")
        if not (folder / "data").is_dir():
            raise AppError(f"Snapshot data directory is missing: {identity}")
        return data

    def record_attempt(self, outcome, identity=None, error=None):
        """Append an outcome without rewriting previous attempts."""
        record = {
            "version": VERSION,
            "source": str(self.config.source_dir),
            "time": utc_now(),
            "outcome": outcome,
            "snapshot_id": identity,
            "error": str(error)[:2000] if error else None,
        }
        # An interrupted or disk-full write cannot truncate earlier attempt history.
        stamp = record["time"].replace(":", "")
        atomic_json(self.root / "attempts" / f"{stamp}-{uuid.uuid4().hex}.json", record)

    def latest_attempt(self):
        """Read the latest outcome, including the legacy log when needed."""
        return next(iter(self.recent_attempts(1)), None)

    def recent_attempts(self, limit):
        """Read a bounded number of recent attempts in newest-first order."""
        self.check_identity()
        attempts = self.root / "attempts"
        no_symlinks(attempts)
        if attempts.exists():
            if not attempts.is_dir():
                raise AppError(f"Expected an attempt metadata directory: {attempts}")
            # Ignore temporary metadata files while a new attempt is being written.
            recent = sorted((p for p in attempts.glob("*.json") if not p.name.startswith(".")),
                            reverse=True)[:limit]
            if recent:
                return [self._validate_attempt(read_json(path)) for path in recent]

        # Read older repositories' append log until this version records an attempt.
        log = self.root / "attempts.jsonl"
        no_symlinks(log)
        if not log.exists():
            return []
        recent = deque(maxlen=limit)
        try:
            plain_file(log)  # Malformed metadata such as a FIFO must not block status.
            with log.open(encoding="utf-8") as stream:
                for line in stream:
                    if line.strip():
                        recent.appendleft(self._validate_attempt(json.loads(line)))
        except (ValueError, OSError) as exc:
            raise AppError(f"Invalid backup attempt log: {exc}") from exc
        return list(recent)

    def _validate_attempt(self, record):
        if (not isinstance(record, dict) or record.get("version") != VERSION
                or record.get("source") != str(self.config.source_dir)
                or record.get("outcome") not in ("success", "failed")):
            raise AppError("Invalid backup attempt record.")
        parse_time(record.get("time"))
        if record["outcome"] == "success":
            snapshot_id(record.get("snapshot_id"))
        elif not isinstance(record.get("error"), str) or not record["error"]:
            raise AppError("Failed backup attempt is missing its error message.")
        return record

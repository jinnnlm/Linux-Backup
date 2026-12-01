"""Shared operations for commands, the numbered menu, and scheduled backups."""
from datetime import datetime, timezone
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import subprocess
import tempfile
import uuid

from .errors import AppError, BaselineMissing
from .manifests import atomic_json, manifest, parse_time
from .paths import disjoint, no_symlinks, open_directory, relative_file, user_path
from .repository import Repository, require_linux
from .scanner import digest_stream, scan

MIB = 1024 * 1024


def baseline_revision(repo):
    """Identify the approved file shown in a review, including the absent state."""
    no_symlinks(repo.baseline_path)
    try:
        info = repo.baseline_path.stat()
    except FileNotFoundError:
        return ()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def create_baseline(config, *, replace=False, expected_revision=None):
    """Record explicit approval independently of the snapshot history."""
    repo = Repository(config)
    with repo.lock():
        no_symlinks(repo.baseline_path)
        # GUI confirmations take place before locking. Check approval again
        # while holding the writer lock, including runs from other processes.
        if expected_revision is not None and baseline_revision(repo) != expected_revision:
            raise AppError("The approved baseline changed since review. Review it again.")
        if repo.baseline_path.exists() and not replace:
            raise AppError("A baseline already exists. Review the source, then use baseline --replace intentionally.")
        scanned = scan(config.source_dir)
        data = manifest("baseline", config.source_dir, scanned.files, skipped=scanned.skipped)
        atomic_json(repo.baseline_path, data)
        return data


def compare_files(approved, current, snapshots=()):
    """Find content AND mode matches, newest by manifest creation time."""
    ordered = sorted(snapshots, key=lambda m: (parse_time(m["created_at"]), m["id"]), reverse=True)
    changes = []
    totals = {"added": 0, "deleted": 0, "content-modified": 0, "permission-changed": 0}
    for path in sorted(set(approved) | set(current)):
        before, after = approved.get(path), current.get(path)
        categories = []
        if before is None:
            categories.append("added")
        elif after is None:
            categories.append("deleted")
        else:
            if before["sha256"] != after["sha256"]:
                categories.append("content-modified")
            if before["mode"] != after["mode"]:
                categories.append("permission-changed")
        if categories:
            for category in categories:
                totals[category] += 1
            match = matched_digest = None
            recovery = "No approved baseline version"
            if before is not None:
                recovery = "No matching snapshot"
                # Approval requires both the original bytes and access mode.
                for snapshot in ordered:
                    saved = snapshot["files"].get(path)
                    if saved and saved["sha256"] == before["sha256"] and saved["mode"] == before["mode"]:
                        match = snapshot["id"]
                        matched_digest = saved["sha256"]
                        recovery = "Approved version available"
                        break
            changes.append({
                "path": path,
                "categories": categories,
                "snapshot_id": match,
                "baseline_sha256": before["sha256"] if before is not None else None,
                "snapshot_sha256": matched_digest,
                "recovery": recovery,
            })
    return {
        "changes": changes,
        "totals": totals,
        "changed_paths": len(changes),
        "scanned_files": len(current),
    }


def audit(config):
    """Compare the live source to user approval and locate matching snapshots."""
    repo = Repository(config)
    baseline = repo.baseline()  # Fail before scanning if trust metadata is missing/corrupt.
    current = scan(config.source_dir)
    snapshots = repo.snapshots()
    result = compare_files(baseline["files"], current.files, snapshots)
    result["baseline_time"] = baseline["created_at"]
    result["skipped"] = current.skipped
    result["latest"] = snapshots[0] if snapshots else None
    return result


def free_space(repository):
    """Return available bytes on the destination filesystem, even on first use."""
    existing = repository
    while not existing.exists():
        existing = existing.parent
    return shutil.disk_usage(existing).free


def run_rsync(source, data, files, previous=None):
    """Copy scanned files into staging, reusing unchanged inodes when possible."""
    executable = shutil.which("rsync")
    if not executable:
        raise AppError("rsync is missing. Install it on Kali with: sudo apt install rsync")
    args = [executable, "--recursive", "--perms", "--times", "--modify-window=-1", "--checksum",
            "--no-links", "--no-specials", "--no-devices", "--from0", "--files-from=-"]
    if previous:
        # --link-dest can reuse an unchanged inode. Writes stay in the fresh stage.
        args.append(f"--link-dest={previous}")
    args.extend(["--", str(source) + "/", str(data) + "/"])
    # Only scanner-approved regular file paths are copied. NUL framing handles spaces
    # and newlines without invoking a shell. --checksum catches same-size/mtime edits.
    file_list = b"".join(os.fsencode("./" + path) + b"\x00" for path in sorted(files))
    result = subprocess.run(args, input=file_list, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if result.returncode:
        # A partial-transfer exit also fails the backup, even if some files arrived.
        detail = result.stderr.decode("utf-8", errors="replace").strip() or "No diagnostic output"
        raise AppError(
            f"rsync failed (exit {result.returncode}): {detail}. "
            "Check disk space and permissions, then retry with a quiet source."
        )


def backup(config):
    """Build and verify a snapshot under the repository's exclusive writer lock."""
    require_linux()
    repo = Repository(config)
    staging = None
    # All backup entry points acquire this same flock; baseline writes also use it.
    with repo.lock():
        try:
            available = free_space(repo.root)
            if available < config.minimum_free_mib * MIB:
                raise AppError(
                    f"Insufficient free space: {available / MIB:.1f} MiB available, "
                    f"{config.minimum_free_mib:g} MiB required. Free space or lower the configured threshold."
                )
            before = scan(config.source_dir)
            completed = repo.snapshots()
            previous = repo.snapshots_dir / completed[0]["id"] / "data" if completed else None
            staging = Path(tempfile.mkdtemp(prefix=".staging-", dir=repo.root))
            data = staging / "data"
            data.mkdir()
            run_rsync(config.source_dir, data, before.files, previous)
            copied = scan(data)
            # A source re-scan also catches additions/deletions during the copy.
            # Never publish staging data that differs in path, content, or mode.
            if copied.skipped or copied.files != before.files or scan(config.source_dir).files != before.files:
                raise AppError("Backup verification failed: source or copied files changed. Keep the source quiet and retry.")
            identity = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ-") + uuid.uuid4().hex[:8]
            result = manifest("snapshot", config.source_dir, copied.files, id=identity,
                              verified=True, skipped=before.skipped)
            atomic_json(staging / "manifest.json", result)
            no_symlinks(repo.snapshots_dir)
            repo.snapshots_dir.mkdir(exist_ok=True)
            # Same-filesystem rename is the only publication point. We never chmod
            # linked data after rsync: that would also change older snapshots' modes.
            staging.rename(repo.snapshots_dir / identity)
            staging = None
        except (AppError, OSError, subprocess.SubprocessError, KeyboardInterrupt) as exc:
            error = "Interrupted by user" if isinstance(exc, KeyboardInterrupt) else str(exc)
            if staging is not None:
                # Only this run's private staging is removed. Unlinking its reused
                # hard links leaves the contents and modes of older copies intact.
                try:
                    shutil.rmtree(staging)
                except OSError as cleanup_error:
                    error += f". Could not clean staging at {staging}: {cleanup_error}"
            try:
                repo.record_attempt("failed", error=error)
            except (AppError, OSError) as log_error:
                raise AppError(f"Backup failed: {error}. Could not record the attempt: {log_error}") from exc
            if isinstance(exc, KeyboardInterrupt):
                raise
            raise AppError(f"Backup failed: {error}") from exc
        try:
            repo.record_attempt("success", identity)
        except (AppError, OSError) as exc:
            raise AppError(f"Verified snapshot {identity} was published. The attempt log could not be written: {exc}") from exc
        return result


def restore_destination(config, name, output_dir):
    """Resolve and validate the path displayed during restore review."""
    name = relative_file(name)
    output = user_path(output_dir).absolute()
    no_symlinks(output)
    output = output.resolve()
    destination = output / name
    for protected in (config.source_dir, config.repository_dir):
        if not disjoint(output, protected):
            raise AppError("Restore output must be separate from the live source and backup repository.")
    no_symlinks(destination)
    if destination.exists():
        raise AppError(f"Output already exists; choose another output directory: {destination}")
    return output, destination


def restore(config, identity, path, output_dir):
    """Verify one recorded regular file and publish an independent copy."""
    require_linux()
    name = relative_file(path)
    repo = Repository(config)
    saved = repo.snapshot(identity)
    entry = saved["files"].get(name)
    if entry is None:
        raise AppError(f"File is not recorded in this snapshot: {name}")
    output, destination = restore_destination(config, name, output_dir)
    source_root = repo.snapshots_dir / identity / "data"
    source_file = source_root / name
    no_symlinks(source_file)
    parts = PurePosixPath(name).parts
    source_fd = destination_fd = None
    candidate = ".restore-" + uuid.uuid4().hex
    temporary_name = None
    try:
        # Open the entire absolute destination from '/' with O_NOFOLLOW, creating
        # parents relative to descriptors. Existing output is never overwritten.
        destination_fd = open_directory(Path(output.anchor), output.parts[1:] + parts[:-1], create=True)
        source_fd = open_directory(Path(source_root.anchor), source_root.parts[1:] + parts[:-1])
        input_fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=source_fd)
        with os.fdopen(input_fd, "rb") as recovered:
            info = os.fstat(recovered.fileno())
            if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) & 0o777 != entry["mode"]:
                raise AppError("Restore verification failed: snapshot is not a regular file with the recorded mode.")
            if "size" in entry and info.st_size != entry["size"]:
                raise AppError("Restore verification failed: snapshot size does not match its manifest.")
            temp_fd = os.open(candidate, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=destination_fd)
            temporary_name = candidate
            with os.fdopen(temp_fd, "w+b") as exported:
                # Copy the bytes so edits to the recovered file cannot affect a snapshot.
                shutil.copyfileobj(recovered, exported, length=MIB)
                exported.flush()
                exported.seek(0)
                if digest_stream(exported) != entry["sha256"]:
                    raise AppError("Restore verification failed: snapshot contents do not match its manifest.")
                os.fchmod(exported.fileno(), entry["mode"])
                os.fsync(exported.fileno())
        try:
            # Publish the checked temporary copy atomically and fail if the name
            # has become occupied since the earlier destination check.
            os.link(temporary_name, parts[-1], src_dir_fd=destination_fd, dst_dir_fd=destination_fd, follow_symlinks=False)
        except FileExistsError as exc:
            raise AppError(f"Output already exists: {destination}") from exc
        return destination
    except OSError as exc:
        raise AppError(f"Restore failed safely: {exc}. Check the snapshot, output path, and permissions.") from exc
    finally:
        if source_fd is not None:
            os.close(source_fd)
        if destination_fd is not None:
            try:
                if temporary_name is not None:
                    os.unlink(temporary_name, dir_fd=destination_fd)
            finally:
                os.close(destination_fd)


def status(config, *, recent=0):
    """Summarize capacity, approval, backup age, and the latest attempt."""
    repo = Repository(config)
    snapshots = repo.snapshots()
    latest = snapshots[0] if snapshots else None
    available = free_space(repo.root)
    baseline_error = None
    baseline_time = None
    try:
        base = repo.baseline()
        baseline_time = base["created_at"]
        baseline_state = f"Trusted baseline ready (approved at {base['created_at']})"
    except BaselineMissing as exc:
        baseline_state = f"Baseline missing. {exc}"
    except (AppError, OSError) as exc:
        baseline_state = f"Unavailable: {exc}"
        baseline_error = str(exc)
    overdue = True
    age = None
    if latest:
        elapsed = datetime.now(timezone.utc) - parse_time(latest["created_at"])
        age = elapsed.total_seconds() / 3600
        overdue = age > config.overdue_hours
    free_mib = available / MIB
    return {
        "source_dir": str(config.source_dir),
        "repository_dir": str(config.repository_dir),
        "baseline_state": baseline_state,
        "baseline_time": baseline_time,
        "baseline_error": baseline_error,
        "free_mib": free_mib,
        "minimum_free_mib": config.minimum_free_mib,
        "low_space": free_mib < config.minimum_free_mib,
        "latest": latest,
        "backup_age_hours": age,
        "overdue": overdue,
        "overdue_hours": config.overdue_hours,
        "attempt": repo.latest_attempt(),
        "recent": tuple((item["created_at"], item["id"]) for item in snapshots[:recent]),
    }

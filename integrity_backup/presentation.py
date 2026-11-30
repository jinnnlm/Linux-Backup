"""Text shared by the terminal commands, menu, and audit reports."""
import os
from pathlib import Path
from uuid import uuid4

from .errors import AppError
from .paths import inside, no_symlinks, open_directory, user_path


def skipped_text(items):
    """Show the total and the reason each item was excluded."""
    lines = [f"Skipped items: {len(items)}"]
    lines.extend(f"  {item['path']!r}: {item['kind']}" for item in items)
    return "\n".join(lines)


def latest_backup_text(latest):
    if latest is None:
        return "Latest verified backup: no backup yet"
    return f"Latest verified backup: {latest['id']} at {latest['created_at']}"


def audit_text(result):
    """Format the same audit for the menu, command line, and saved report."""
    lines = [
        "FILE INTEGRITY AUDIT",
        f"Baseline: {result['baseline_time']}",
        latest_backup_text(result["latest"]),
        f"Scanned regular files: {result['scanned_files']}",
        skipped_text(result["skipped"]),
        f"Changed paths: {result['changed_paths']}",
    ]
    lines.extend(f"{kind}: {count}" for kind, count in result["totals"].items())
    if not result["changes"]:
        lines.append("No changes. Contents and ordinary access permissions match the trusted baseline.")
    for change in result["changes"]:
        lines.extend(["", f"{change['path']!r}: {', '.join(change['categories'])}",
                      f"  Approved-version snapshot: {change['snapshot_id'] or change['recovery']}"])
    return "\n".join(lines) + "\n"


def status_text(result):
    """Present the last verified snapshot and last attempt as separate facts."""
    attempt = result["attempt"]
    attempt_text = "Latest attempt: none logged"
    if attempt:
        # A legacy failed attempt may omit the snapshot ID. The repository
        # validates the field that belongs to the recorded outcome.
        detail = attempt["snapshot_id"] if attempt["outcome"] == "success" else attempt["error"]
        attempt_text = f"Latest attempt: {attempt['outcome']} at {attempt['time']} — {detail}"
    space = "LOW SPACE" if result["low_space"] else "OK"
    health = "OVERDUE" if result["overdue"] else "Recent recovery point"
    age = result["backup_age_hours"]
    age_text = f", age {age:.1f} hours" if age is not None else ""
    return "\n".join([
        f"Monitored folder: {result['source_dir']}",
        f"Repository: {result['repository_dir']}",
        f"Baseline: {result['baseline_state']}",
        f"Free space: {result['free_mib']:.1f} MiB (minimum {result['minimum_free_mib']:g} MiB) — {space}",
        latest_backup_text(result["latest"]),
        f"Backup health: {health} (limit {result['overdue_hours']:g} hours{age_text})",
        attempt_text,
    ]) + "\n"


def save_report(config, filename, text):
    """Write a complete UTF-8 report outside the source and repository."""
    path = user_path(filename).absolute()
    no_symlinks(path)
    path = path.resolve()
    if inside(path, config.source_dir) or inside(path, config.repository_dir):
        raise AppError("Save reports outside the source and repository (for example reports/audit.txt).")
    return publish_report(path, text)


def publish_report(path, text):
    """Publish a checked destination atomically, without replacing any file."""
    if path.exists():
        raise AppError(f"Report destination already exists: {path}. Choose a new file.")
    fd = open_directory(Path(path.anchor), path.parent.parts[1:], create=True)
    temporary = None
    try:
        name = f".report-{uuid4().hex}"
        descriptor = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
        temporary = name
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        # Linking in the opened parent avoids both clobbering an existing name and
        # following a symlink introduced after the initial destination checks.
        os.link(temporary, path.name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
    except OSError as exc:
        raise AppError(f"Could not publish report {path}: {exc}") from exc
    finally:
        try:
            if temporary is not None:
                os.unlink(temporary, dir_fd=fd)
        finally:
            os.close(fd)
    return path

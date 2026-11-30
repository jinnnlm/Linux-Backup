"""Text shared by the terminal commands, menu, and audit reports."""
import os
import tempfile

from .errors import AppError
from .paths import inside, no_symlinks, user_path


def skipped_text(items):
    return "\n".join([f"Skipped items: {len(items)}", *(
        f"  {item['path']!r}: {item['kind']}" for item in items
    )])


def audit_text(result):
    latest = result["latest"]
    lines = ["FILE INTEGRITY AUDIT", f"Baseline: {result['baseline_time']}",
             (f"Latest verified backup: {latest['id']} at {latest['created_at']}" if latest
              else "Latest verified backup: no backup yet"),
             f"Scanned regular files: {result['scanned_files']}", skipped_text(result["skipped"]),
             f"Changed paths: {result['changed_paths']}"]
    lines.extend(f"{kind}: {count}" for kind, count in result["totals"].items())
    if not result["changes"]:
        lines.append("No changes. Contents and ordinary access permissions match the trusted baseline.")
    for change in result["changes"]:
        lines.extend(["", f"{change['path']!r}: {', '.join(change['categories'])}",
                      f"  Approved-version snapshot: {change['snapshot_id'] or change['recovery']}"])
    return "\n".join(lines) + "\n"


def status_text(result):
    latest, attempt = result["latest"], result["attempt"]
    return "\n".join([
        f"Monitored folder: {result['source_dir']}", f"Repository: {result['repository_dir']}",
        f"Baseline: {result['baseline_state']}",
        f"Free space: {result['free_mib']:.1f} MiB (minimum {result['minimum_free_mib']:g} MiB)" + (" — LOW SPACE" if result["low_space"] else " — OK"),
        f"Latest verified backup: {latest['id']} at {latest['created_at']}" if latest else "Latest verified backup: no backup yet",
        f"Backup health: {'OVERDUE' if result['overdue'] else 'Recent recovery point'} (limit {result['overdue_hours']:g} hours)",
        (f"Latest attempt: {attempt['outcome']} at {attempt['time']} — {attempt['snapshot_id'] or attempt['error']}" if attempt else "Latest attempt: none logged"),
    ]) + "\n"


def save_report(config, filename, text):
    path = user_path(filename).absolute()
    no_symlinks(path)
    path = path.resolve()
    if inside(path, config.source_dir) or inside(path, config.repository_dir):
        raise AppError("Save reports outside the source and repository (for example reports/audit.txt).")
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".report-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return path

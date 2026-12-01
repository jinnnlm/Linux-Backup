"""Read-only status and audit reviews across explicitly chosen Backup Profiles."""
import os
from dataclasses import dataclass

from . import service
from .config import Config, require_source
from .coordination import check_paths
from .errors import AppError, RepositoryBusy
from .manifests import utc_now
from .paths import disjoint, inside, no_symlinks, user_path
from .presentation import audit_text, publish_report, status_text
from .profiles import Profile


def heading(entry):
    return f"Backup Profile: {entry.name} [{entry.id}]\nSource: {str(entry.source)!r}"


def failure_code(current, error):
    """Any operational error outranks retryable contention in a combined result."""
    return 3 if current != 1 and isinstance(error, RepositoryBusy) else 1


def load_review_profile(registry, entry, *, check_source=True):
    check_paths(registry.root, *entry.paths, identity=entry.id)
    return registry.load(entry, check_source=check_source)


@dataclass(frozen=True)
class Observation:
    entry: Profile
    started: str
    finished: str
    config: Config | None = None
    result: dict | None = None
    error: Exception | None = None
    incomplete: bool = False

    def text(self):
        if self.incomplete:
            return "Incomplete — interrupted or not run"
        if self.error is not None:
            return f"ERROR — not evaluated: {self.error}"
        return audit_text(self.result).rstrip()


def observe_audit(entry, load, *, started=None):
    """Return one audit observation without formatting or terminal input."""
    started = started or utc_now()
    try:
        config = load(entry)
        result = service.audit(config)
    except (AppError, OSError) as exc:
        return Observation(entry, started, utc_now(), error=exc)
    return Observation(entry, started, utc_now(), config=config, result=result)


def observation_report(observations):
    """Export the exact observations shown in the desktop results."""
    lines = ["Selected Backup Profiles Audit",
             "Each observation describes what was found when that profile was checked."]
    for item in observations:
        lines.extend(("", heading(item.entry), f"Observation started: {item.started}", item.text(),
                      f"Observation finished: {item.finished}"))
    return "\n".join(lines) + "\n"


def overview(registry, entries):
    """Check availability and metadata without auditing source contents."""
    if not entries:
        print("No Backup Profiles. Use Add Backup Profile to protect an existing folder.")
        return 0
    print("All Backup Profiles Status (files not audited)")
    code = 0
    for entry in entries:
        print(f"\n{heading(entry)}")
        source_state = "Unknown"
        try:
            config = load_review_profile(registry, entry, check_source=False)
            try:
                require_source(config.source_dir)
                source_state = "Available"
            except (AppError, OSError) as exc:
                source_state = f"Unavailable — {exc}"
                code = failure_code(code, exc)
            result = service.status(config)
            if result["baseline_error"]:
                code = 1
            print(f"Source availability: {source_state}\nBackup repository: {entry.repository}"
                  f"\nRestore destination: {entry.restore or 'Not configured'}")
            print(status_text(result), end="")
        except (AppError, OSError) as exc:
            code = failure_code(code, exc)
            print(f"Source availability: {source_state}\nBaseline: Unknown\nLatest verified backup: Unknown"
                  f"\nBackup health: Unavailable\nLatest attempt: Unknown\nError: {exc}")
    return code


def report_destination(registry, filename, entries):
    """Check every registered path before reading any source for a report."""
    path = user_path(filename).absolute()
    no_symlinks(path)
    path = path.resolve()
    check_paths(registry.root, path)
    if inside(path, registry.root):
        raise AppError("Report destination must be outside application and Backup Profile settings.")
    if path.exists():
        raise AppError(f"Report destination already exists: {path}. Choose a new file.")
    for entry in entries:
        try:
            registry.load(entry, check_source=False)
        except (AppError, OSError) as exc:
            raise AppError(f"Cannot verify report destination against {entry.name} [{entry.id}]: {exc}") from exc
        if any(folder is not None and inside(path, folder) for folder in entry.paths):
            raise AppError(f"Unsafe report destination inside {entry.name} [{entry.id}] storage: {path}")
    parent = path.parent
    while not parent.exists():
        parent = parent.parent
    if not parent.is_dir() or not os.access(parent, os.W_OK | os.X_OK):
        raise AppError(f"Report destination parent is not writable: {parent}")
    return path


def save_profile_report(registry, path, content):
    """Publish a complete report without replacing an existing file or following links."""
    # A profile may have been added during the scans. Recheck the current catalog
    # under its short write lock before opening the output directory.
    with registry.write_lock():
        path = report_destination(registry, path, registry.entries())
        return publish_report(path, content)


def guard_restore_output(registry, selected, directory):
    """Keep a custom restore destination out of every other profile."""
    output = user_path(directory).absolute()
    no_symlinks(output)
    output = output.resolve()
    if any(not disjoint(output, path) for path in registry.metadata_paths):
        raise AppError("Restore destination must be separate from application settings.")
    for entry in registry.entries():
        if entry.id != selected.id and any(path is not None and not disjoint(output, path) for path in entry.paths):
            raise AppError(f"Restore destination overlaps Backup Profile {entry.name} [{entry.id}].")


def audit_profiles(registry, selected, report=None, *, entries):
    """Evaluate a snapshot of the requested entries and keep partial results honest."""
    targets = tuple(selected)
    if not targets:
        raise AppError("No Backup Profiles configured. Add a Backup Profile before auditing.")
    path = report_destination(registry, report, entries) if report is not None else None
    details = []
    summary = []
    code = 0

    def emit(text):
        print(text)
        if path is not None:
            details.append(text)

    emit(f"Selected Backup Profiles Audit — started {utc_now()}\n"
         "Each audit is an on-demand observation. Sources are checked sequentially and may change afterward.")
    for entry in targets:
        emit(f"Selected: {entry.name} [{entry.id}] — {str(entry.source)!r}")
    try:
        for entry in targets:
            started = utc_now()
            emit(f"\n{heading(entry)}\nObservation started: {started}")
            item = observe_audit(entry, lambda target: load_review_profile(registry, target), started=started)
            emit(item.text())
            if item.error is None:
                result = item.result
                counts = ", ".join(f"{kind} {count}" for kind, count in result["totals"].items())
                outcome = f"OK — {result['changed_paths']} unique changed paths, {counts}"
            else:
                code = failure_code(code, item.error)
                outcome = item.text()
            emit(f"Observation finished: {item.finished}")
            summary.append(f"{entry.name} [{entry.id}]: {outcome}")
    except KeyboardInterrupt:
        emit("\nAudit interrupted. The following results are incomplete:")
        for entry in targets[len(summary):]:
            summary.append(f"{entry.name} [{entry.id}]: INCOMPLETE — interrupted or not run")
        code = 130

    emit(f"\nAudit summary — {utc_now()}\n" + "\n".join(summary))
    if path is not None and code != 130:
        try:
            save_profile_report(registry, path, "\n".join(details) + "\n")
        except (AppError, OSError) as exc:
            raise AppError(f"Combined report was not saved: {exc}") from exc
        print(f"Report saved: {path}")
    return code

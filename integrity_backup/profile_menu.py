"""Interactive Backup Profile selection and setup prompts."""
from pathlib import Path
import shlex
import sys

from .config import DEFAULT_MINIMUM_FREE_MIB, DEFAULT_OVERDUE_HOURS, validate_config
from .errors import AppError
from .profiles import new_id, profile_name, storage_prefix
from .reviews import audit_profiles, heading, overview


def show_details(config, entry):
    print(heading(entry) if entry else f"Explicit Configuration\nSource: {config.source_dir}")
    print(f"Backup repository: {config.repository_dir}\nRestore destination: {config.restore_dir or 'Not configured'}")
    print(f"Minimum free space: {config.minimum_free_mib:g} MiB\nOverdue after: {config.overdue_hours:g} hours")
    if entry:
        print("Backup command: " + shlex.join(["linux-backup", "--profile", entry.id, "backup"]))


def add_profile(registry):
    """Review a new profile before writing any settings or touching its storage."""
    print("Add Backup Profile")
    print("Choose an existing folder. Its files stay in place; regular files and nested folders are checked and backed up.")
    name = profile_name(input("Display name (example: Thesis): "))
    source = input("Existing source folder (example: ~/Desktop/Thesis): ")
    identity = new_id()
    # Suggest names only during creation. Later operations use saved paths so
    # existing ID-only, imported, and custom directories keep their data.
    folder = f"{storage_prefix(name)}-{identity}"
    raw = {
        "source_dir": source,
        "repository_dir": str(Path.home() / "Backups/LinuxBackup" / folder),
        "restore_dir": str(Path.home() / "Recovered/LinuxBackup" / folder),
        "minimum_free_mib": DEFAULT_MINIMUM_FREE_MIB,
        "overdue_hours": DEFAULT_OVERDUE_HOURS,
    }
    print(f"Suggested backup repository: {raw['repository_dir']}")
    print(f"Suggested restore destination: {raw['restore_dir']}")
    choice = input("Use suggested storage and thresholds? [Enter=yes, c=customize, q=cancel]: ").strip().casefold()
    if choice == "q":
        print("Backup Profile creation cancelled.")
        return
    if choice == "c":
        for key, label in (("repository_dir", "Backup repository"), ("restore_dir", "Restore destination")):
            raw[key] = input(f"{label} [{raw[key]}]: ") or raw[key]
        for key, label in (("minimum_free_mib", "Minimum free space (MiB)"), ("overdue_hours", "Overdue after (hours)")):
            answer = input(f"{label} [{raw[key]}]: ").strip()
            if answer:
                try:
                    raw[key] = float(answer)
                except ValueError as exc:
                    raise AppError(f"{label} must be a number.") from exc
    elif choice not in ("", "y", "yes"):
        raise AppError("Choose Enter for suggested settings, c to customize, or q to cancel.")

    # Resolve relative paths entered at the terminal from the current directory.
    config = validate_config(raw, Path.cwd() / "config.json")
    print(f"Review Backup Profile: {name} [{identity}]\nSource: {config.source_dir}")
    print(f"Backup repository: {config.repository_dir}\nRestore destination: {config.restore_dir}")
    print(f"Minimum free space: {config.minimum_free_mib:g} MiB\nOverdue after: {config.overdue_hours:g} hours")
    if input("Save this Backup Profile? Type yes: ").strip().casefold() != "yes":
        print("Backup Profile creation cancelled.")
        return
    registry.add(identity, name, config)
    print(f"Saved Backup Profile: {name} [{identity}]")
    print("Create Baseline approves the current file state. Run Backup stores recoverable data.")


def show_profiles(entries, *, numbered=False):
    if not entries:
        print("No Backup Profiles. You can add an existing folder with Add Backup Profile.")
    for index, entry in enumerate(entries, 1):
        prefix = f"{index}. " if numbered else ""
        print(f"{prefix}{entry.name} [{entry.id}] — {str(entry.source)!r}")


def choose_audit(registry, entries):
    if not entries:
        print("No Backup Profiles to audit. Add one first.")
        return 0
    print("Audit Selected Profiles")
    show_profiles(entries, numbered=True)
    by_number = {str(index): entry.id for index, entry in enumerate(entries, 1)}
    while True:
        answer = input("Choose numbers (1,3,5), All, or Enter/q to cancel: ").strip().casefold()
        if answer in ("", "q"):
            print("Audit cancelled.")
            return 0
        if answer == "all":
            selected = entries
            break
        tokens = [part.strip() for part in answer.split(",")]
        if all(token in by_number for token in tokens):
            selected = registry.select_ids([by_number[token] for token in tokens], entries)
            break
        print("Invalid selection. Enter listed numbers separated by commas, or All.")
    for entry in selected:
        print(f"Selected: {entry.name} [{entry.id}] — {str(entry.source)!r}")
    report = input("Combined report path (Enter for no report, q to cancel): ")
    if report.strip().casefold() == "q":
        print("Audit cancelled.")
        return 0
    return audit_profiles(registry, selected, report if report.strip() else None, entries=entries)


def selector(registry, action_menu):
    """Use each displayed list as a fixed map from numbers to stable IDs."""
    try:
        migrated = registry.register_legacy()
        if migrated:
            print(f"Registered existing settings as Backup Profile {migrated.name} [{migrated.id}].")
    except (AppError, OSError) as exc:
        print(f"Could not register the legacy default configuration: {exc}", file=sys.stderr)

    while True:
        entries = registry.entries()
        print("\nSelect Backup Profile")
        show_profiles(entries, numbered=True)
        print("  A. Add Backup Profile\n  S. View All Profiles Status\n  U. Audit Selected Profiles\n  Q. Exit")
        # An index refers only to the list just shown, even if another process adds an entry.
        by_number = {str(index): entry for index, entry in enumerate(entries, 1)}
        try:
            choice = input("Choose a profile number or action: ").strip().casefold()
            if choice == "q":
                print("Menu closed.")
                return 0
            if choice == "a":
                add_profile(registry)
            elif choice == "s":
                overview(registry, entries)
            elif choice == "u":
                if choose_audit(registry, entries) == 130:
                    return 130
            elif choice in by_number:
                entry = by_number[choice]
                try:
                    config = registry.load(entry)
                except (AppError, OSError) as exc:
                    raise AppError(f"Backup Profile {entry.name} [{entry.id}] is unavailable: {exc}") from exc
                if not action_menu(config, entry=entry, registry=registry):
                    return 0
            else:
                print("Invalid selection. Choose a listed number or A, S, U, Q.")
        except EOFError:
            print("\nMenu closed (end of input).")
            return 0
        except (AppError, OSError) as exc:
            print(f"Error: {exc}", file=sys.stderr)

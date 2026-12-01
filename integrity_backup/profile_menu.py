"""Interactive Backup Profile selection and setup prompts."""
from pathlib import Path
import shlex
import sys

from .config import DEFAULT_MINIMUM_FREE_MIB, DEFAULT_OVERDUE_HOURS, validate_config
from .coordination import check_paths
from .errors import AppError
from .management import (LABELS, execute_move, operation, rename_profile, review_move, show_plan,
                         suggested_folder)
from .profiles import new_id, profile_name, storage_prefix
from .reviews import audit_profiles, heading, load_review_profile, overview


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
    with operation(registry):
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
    with operation(registry):
        latest = registry.entries()
        selected = registry.select_ids([entry.id for entry in selected], latest)
        return audit_profiles(registry, selected, report if report.strip() else None, entries=latest)


def manage_profile(registry, identity):
    """Manage saved paths even when a profile's source is offline."""
    while True:
        choice = None
        try:
            with operation(registry):
                check_paths(registry.root, identity=identity)
                entry = registry.find(identity)
                config = load_review_profile(registry, entry, check_source=False)
            print("\nManage Profile")
            show_details(config, entry)
            print("  1. Rename Backup Profile\n  2. Change Backup Repository\n"
                  "  3. Change Restore Destination\n  4. Back")
            choice = input("Choose a management action (1-4): ").strip()
            if choice in ("4", "q"):
                return
            if choice == "1":
                print("This changes the display label. Use the storage actions to move directories.")
                label = input(f"New display name [{entry.name}] (Enter to cancel): ")
                if label.strip():
                    label = profile_name(label)
                    if input(f"Rename {entry.name} to {label} [{entry.id}]? Type yes: ").strip().casefold() == "yes":
                        rename_profile(registry, identity, label, reviewed=entry.name)
                        continue
                print("Rename cancelled.")
            elif choice in ("2", "3"):
                key = "repository_dir" if choice == "2" else "restore_dir"
                suggestion = suggested_folder(entry, key)
                new = input(f"{LABELS[key]} (complete new directory) [{suggestion}] (q to cancel): ").strip()
                if new.casefold() == "q":
                    print("Storage change cancelled.")
                    continue
                reviewed_entry, move, plan = review_move(registry, identity, key, new or suggestion)
                show_plan(registry, reviewed_entry, move, plan)
                if plan is not None:
                    if input("Apply this storage change? Type yes: ").strip().casefold() == "yes":
                        execute_move(registry, move, plan)
                    else:
                        print("Storage change cancelled.")
            else:
                print("Invalid selection. Enter a number from 1 to 4.")
        except EOFError:
            print("\nManagement closed (end of input).")
            return
        except (AppError, OSError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            if choice is None:
                return


def selector(registry, action_menu):
    """Use each displayed list as a fixed map from numbers to stable IDs."""
    try:
        with operation(registry):
            migrated = registry.register_legacy()
        if migrated:
            print(f"Registered existing settings as Backup Profile {migrated.name} [{migrated.id}].")
    except (AppError, OSError) as exc:
        print(f"Could not register the legacy default configuration: {exc}", file=sys.stderr)

    while True:
        with operation(registry):
            entries = registry.entries()
        print("\nSelect Backup Profile")
        show_profiles(entries, numbered=True)
        print("  A. Add Backup Profile\n  S. View All Profiles Status\n  U. Audit Selected Profiles\n"
              "  M. Manage Profile\n  Q. Exit")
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
                with operation(registry):
                    overview(registry, registry.entries())
            elif choice == "u":
                if choose_audit(registry, entries) == 130:
                    return 130
            elif choice == "m":
                if not entries:
                    print("No registered Backup Profiles to manage.")
                    continue
                show_profiles(entries, numbered=True)
                selected = input("Choose a registered profile number (Enter to cancel): ").strip()
                if selected in by_number:
                    manage_profile(registry, by_number[selected].id)
                elif selected:
                    print("Invalid selection. Enter a listed profile number.")
            elif choice in by_number:
                entry = by_number[choice]
                try:
                    if not action_menu(entry.id):
                        return 0
                except (AppError, OSError) as exc:
                    raise AppError(f"Backup Profile {entry.name} [{entry.id}] is unavailable: {exc}") from exc
            else:
                print("Invalid selection. Choose a listed number or A, S, U, M, Q.")
        except EOFError:
            print("\nMenu closed (end of input).")
            return 0
        except (AppError, OSError) as exc:
            print(f"Error: {exc}", file=sys.stderr)

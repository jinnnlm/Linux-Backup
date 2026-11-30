"""Argparse and numbered menu front ends for the same terminal operations."""
import argparse
import sys

from . import service
from .config import default_config_path, load_config, setup_config
from .errors import AppError, RepositoryBusy
from .paths import user_path
from .presentation import audit_text, save_report, skipped_text, status_text
from .profile_menu import add_profile, selector, show_details, show_profiles
from .profiles import ProfileRegistry
from .repository import Repository, require_linux
from .reviews import audit_profiles, guard_restore_output, heading, overview, report_destination, save_profile_report


def parser():
    """Define the commands accepted by both entry points."""
    command = argparse.ArgumentParser(
        description="Linux Backup — Linux File Integrity, Backup, and Recovery Utility",
        epilog="Run without a subcommand to select a Backup Profile. Scheduled commands can use --profile ID.",
    )
    target = command.add_mutually_exclusive_group()
    target.add_argument(
        "--config",
        help="JSON config before the subcommand. Default: $XDG_CONFIG_HOME/linux-backup/config.json "
             "or ~/.config/linux-backup/config.json",
    )
    target.add_argument("--profile", metavar="PROFILE_ID", help="Select a Backup Profile by stable ID")
    commands = command.add_subparsers(dest="command")

    def add(name, description):
        return commands.add_parser(name, help=description, description=description)

    add("menu", "Select a Backup Profile or open the explicitly selected action menu")
    add("setup", "Create or deliberately replace a legacy or explicit configuration")
    profiles = add("profiles", "List, add, or review Backup Profiles")
    profile_commands = profiles.add_subparsers(dest="profile_command")
    profile_commands.add_parser("add", help="Add a Backup Profile interactively")
    profile_commands.add_parser("status", help="Read status metadata for all Backup Profiles")
    combined = profile_commands.add_parser("audit", help="Audit only the requested Backup Profiles")
    selection = combined.add_mutually_exclusive_group(required=True)
    selection.add_argument("--ids", metavar="PROFILE_ID", nargs="+", help="Stable IDs from linux-backup profiles")
    selection.add_argument("--all", action="store_true", help="Explicitly audit every registered Backup Profile")
    combined.add_argument("--report", metavar="REPORT_PATH", help="Save a combined report at a new, safe path")
    baseline = add("baseline", "Approve the current source contents and access permissions")
    baseline.add_argument("--replace", action="store_true", help="Intentionally replace an existing trusted baseline")
    audit = add("audit", "Compare with the approved baseline and find matching recovery snapshots")
    audit.add_argument("--report", metavar="REPORT_PATH", help="Write a text report outside the source and repository")
    add("backup", "Create and verify a full or incremental snapshot")
    add("snapshots", "List completed verified snapshots, newest first")
    restore = add("restore", "Verify and export one file to a separate directory")
    restore.add_argument("snapshot_id", metavar="SNAPSHOT_ID", help="Completed ID from snapshots or an audit recommendation")
    restore.add_argument("relative_file", metavar="RELATIVE_FILE", help="File path within the snapshot, including any nested directories")
    restore.add_argument("--output-dir", required=True, metavar="DIRECTORY", help="Separate destination directory for the independent copy")
    add("status", "Show free space, the latest verified backup, age, and last attempt")
    return command


def run_operation(config, command, *, replace=False, report=None,
                  snapshot_id=None, relative_file=None, output_dir=None,
                  entry=None, registry=None):
    """Dispatch and display an operation for either the menu or a command."""
    if entry:
        print(heading(entry))
    if command == "baseline":
        result = service.create_baseline(config, replace=replace)
        print(f"Trusted baseline saved: {len(result['files'])} regular files at {result['created_at']}")
        print(skipped_text(result["skipped"]))
    elif command == "audit":
        path = report_destination(registry, report, registry.entries()) if entry and report is not None else None
        output = audit_text(service.audit(config))
        if report is not None:
            path = save_profile_report(registry, path, output) if entry else save_report(config, report, output)
            print(f"Report saved: {path}")
        print(output, end="")
    elif command == "backup":
        result = service.backup(config)
        print(f"Verified backup published: {result['id']} at {result['created_at']}")
        print(skipped_text(result["skipped"]))
    elif command == "snapshots":
        results = Repository(config).snapshots()
        for item in results:
            print(f"{item['id']}  {item['created_at']}  {len(item['files'])} files  verified")
        if not results:
            print("No completed snapshots yet. Run backup first.")
    elif command == "restore":
        if entry:
            guard_restore_output(registry, entry, output_dir)
        output = service.restore(config, snapshot_id, relative_file, output_dir)
        print(f"Verified file restored to: {output}")
    elif command == "status":
        print(status_text(service.status(config)), end="")


MENU = {
    "1": ("baseline", "Create Baseline"),
    "2": ("audit", "Run Audit"),
    "3": ("backup", "Run Backup"),
    "4": ("snapshots", "List Snapshots"),
    "5": ("restore", "Restore File"),
    "6": ("status", "Backup Status"),
    "7": ("exit", "Exit"),
    "8": ("details", "View Profile Details"),
    "9": ("switch", "Switch Profile"),
}


def run_menu(config, *, entry=None, registry=None):
    """Run one context's action menu. A true return requests the selector."""
    def operate(command, **options):
        run_operation(config, command, entry=entry, registry=registry, **options)

    while True:
        print("\nLinux Backup")
        print(heading(entry) if entry else f"Explicit Configuration\nSource: {config.source_dir}")
        for number, (_, label) in MENU.items():
            print(f"  {number}. {label}")
        try:
            choice = input("Choose an option (1-9): ").strip()
            if choice not in MENU:
                print("Invalid selection. Enter a number from 1 to 9.")
                continue
            command = MENU[choice][0]
            if command == "exit":
                print("Menu closed.")
                return False
            if command == "switch":
                return True
            if command == "details":
                show_details(config, entry)
            elif command == "baseline":
                replace = Repository(config).baseline_path.exists()
                if replace:
                    answer = input("Replace the current approved baseline? Type yes: ")
                    if answer.strip().lower() != "yes":
                        print("Baseline replacement cancelled.")
                        continue
                operate(command, replace=replace)
            elif command == "restore":
                operate("snapshots")
                identity = input("Snapshot ID: ").strip()
                filename = input("Relative file path: ")
                default = f" [{config.restore_dir}]" if config.restore_dir is not None else ""
                directory = input(f"Output directory{default}: ") or config.restore_dir
                if directory is None:
                    raise AppError("Enter an output directory or set restore_dir in the configuration.")
                directory = user_path(directory).absolute()
                print(f"\nSnapshot: {identity}\nFile: {filename!r}\nDestination folder: {directory}")
                if input("Restore this file? Type yes: ").strip().lower() != "yes":
                    print("Restore cancelled.")
                    continue
                operate(command, snapshot_id=identity, relative_file=filename, output_dir=directory)
            else:
                operate(command)
        except EOFError:
            print("\nMenu closed (end of input).")
            return False
        except (AppError, OSError) as exc:
            print(f"Error: {exc}", file=sys.stderr)


def main(argv=None):
    """Select the interface and translate operational errors to exit codes."""
    # argparse handles help and reports syntax errors as exit 2 before config is read.
    cli = parser()
    args = vars(cli.parse_args(argv))
    identity = args.pop("profile")
    selected = args.pop("config")
    command = args["command"]
    if command == "profiles" and (identity is not None or selected is not None):
        cli.error("profiles commands use the catalog and do not accept --profile or --config")
    if command == "setup" and identity is not None:
        cli.error("setup configures a legacy JSON file. Use profiles add for a Backup Profile.")
    try:
        require_linux()
        # Explicit configs and legacy commands remain independent of the catalog.
        if command == "profiles":
            registry = ProfileRegistry()
            action = args["profile_command"]
            if action == "add":
                registry.entries()  # Report a broken catalog before prompting.
                add_profile(registry)
                return 0
            entries = registry.entries()
            if action == "status":
                return overview(registry, entries)
            if action == "audit":
                targets = entries if args["all"] else registry.select_ids(args["ids"], entries)
                return audit_profiles(registry, targets, args["report"], entries=entries)
            show_profiles(entries)
            return 0
        if command in (None, "menu") and selected is None and identity is None:
            return selector(ProfileRegistry(), run_menu)
        if command == "setup":
            path = user_path(selected).absolute() if selected is not None else default_config_path()
            setup_config(path)
            return 0
        registry = entry = None
        if identity is not None:
            registry = ProfileRegistry()
            entry = registry.find(identity)
            config = registry.load(entry)
        else:
            path = user_path(selected).absolute() if selected is not None else default_config_path()
            config = load_config(path)
        if command in (None, "menu"):
            if run_menu(config, entry=entry, registry=registry):
                return selector(registry or ProfileRegistry(), run_menu)
        else:
            run_operation(config, entry=entry, registry=registry, **args)
        return 0
    except RepositoryBusy as exc:
        # RepositoryBusy is an AppError, so its retryable exit must come first.
        print(f"Error: {exc}", file=sys.stderr)
        return 3
    except (AppError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except EOFError:
        print("\nSetup cancelled (end of input).", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        return 130

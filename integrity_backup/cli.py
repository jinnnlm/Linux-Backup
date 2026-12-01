"""Argparse and numbered menu front ends for the same terminal operations."""
import argparse
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import sys

from . import service
from .config import load_config, require_source, setup_config, validate_config
from .coordination import check_paths, pending_record
from .errors import AppError, RepositoryBusy
from .management import execute_move, operation, rename_profile, review_move, show_plan
from .manifests import atomic_json
from .paths import disjoint, inside, no_symlinks, plain_file, user_path
from .presentation import audit_text, save_report, skipped_text, status_text
from .profile_menu import add_profile, manage_profile, selector, show_details, show_profiles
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
    profiles = add("profiles", "List, add, review, rename, or move storage for Backup Profiles")
    profile_commands = profiles.add_subparsers(dest="profile_command")
    profile_commands.add_parser("add", help="Add a Backup Profile interactively")
    profile_commands.add_parser("status", help="Read status metadata for all Backup Profiles")
    combined = profile_commands.add_parser("audit", help="Audit only the requested Backup Profiles")
    selection = combined.add_mutually_exclusive_group(required=True)
    selection.add_argument("--ids", metavar="PROFILE_ID", nargs="+", help="Stable IDs from linux-backup profiles")
    selection.add_argument("--all", action="store_true", help="Explicitly audit every registered Backup Profile")
    combined.add_argument("--report", metavar="REPORT_PATH", help="Save a combined report at a new, safe path")
    rename = profile_commands.add_parser("rename", help="Change a registered profile's display label")
    rename.add_argument("id", metavar="PROFILE_ID")
    rename.add_argument("name", metavar="DISPLAY_NAME")
    move = profile_commands.add_parser(
        "move-storage", help="Move one registered profile's storage",
        description="Move one storage directory on the same filesystem to a new directory. "
                    "Update all app sessions and scheduled commands that share this application state first.",
        epilog="A real move prompts for reviewed confirmation on a terminal unless --yes is given.",
    )
    move.add_argument("id", metavar="PROFILE_ID")
    destination = move.add_mutually_exclusive_group(required=True)
    destination.add_argument("--backup-dir", metavar="NEW_DIRECTORY", help="Move an initialized backup repository")
    destination.add_argument("--restore-dir", metavar="NEW_DIRECTORY", help="Move or configure a restore destination")
    approval = move.add_mutually_exclusive_group()
    approval.add_argument("--dry-run", action="store_true", help="Preview storage and settings changes")
    approval.add_argument("--yes", action="store_true", help="Apply the reviewed move without a prompt")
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
        if report is not None:
            guard_output(registry, report)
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
        guard_output(registry, output_dir)
        if entry:
            guard_restore_output(registry, entry, output_dir)
        output = service.restore(config, snapshot_id, relative_file, output_dir)
        print(f"Verified file restored to: {output}")
    elif command == "status":
        print(status_text(service.status(config)), end="")


def guard_output(registry, value):
    path = user_path(value).absolute()
    no_symlinks(path)
    path = path.resolve()
    check_paths(registry.root, path)
    guard_application_settings(registry, path)


def guard_application_settings(registry, *paths):
    if any(path is not None and not disjoint(path, item) for path in paths for item in registry.metadata_paths):
        raise AppError("Repository and output paths must be separate from application settings.")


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
    "10": ("manage", "Manage Profile"),
}


@dataclass(frozen=True)
class Target:
    registry: ProfileRegistry
    identity: str | None
    filename: Path

    @contextmanager
    def open(self, *, check_source=True):
        """Resolve the target while holding the lock for the full path use."""
        registry = self.registry
        with operation(registry):
            entry = None
            if self.identity is not None:
                check_paths(registry.root, identity=self.identity)
                entry = registry.find(self.identity)
                check_paths(registry.root, *entry.paths, identity=self.identity)
                config = registry.load(entry, check_source=False)
            else:
                try:
                    path = self.filename.resolve()
                except RuntimeError as exc:
                    raise AppError(f"Cannot resolve configuration path: {self.filename}") from exc
                pending = pending_record(registry.root)
                if pending is not None:
                    raw, move = pending
                    known_files = [registry.config_path(move.identity)]
                    if isinstance(raw.get("plan"), dict) and raw["plan"].get("alias") is not None:
                        known_files.append(registry.legacy)
                    if path in known_files:
                        raise AppError(move.recovery_message())
                check_paths(registry.root, self.filename, path)
                config = load_config(self.filename, check_source=False)
                check_paths(registry.root, config.source_dir, config.repository_dir, config.restore_dir)
                guard_application_settings(registry, config.repository_dir, config.restore_dir)
            if check_source:
                require_source(config.source_dir)
            yield config, entry


def run_menu(target):
    """Run one context's action menu. A true return requests the selector."""
    registry = target.registry

    def operate(command, *, reviewed=None, **options):
        with target.open() as (current, entry):
            if reviewed is not None and current != reviewed:
                raise AppError("The profile paths or settings changed since review. Review the action again.")
            run_operation(current, command, entry=entry, registry=registry, **options)

    # Match command availability on entry. After that, each action opens the
    # latest configuration and releases the lock before the next prompt.
    with target.open():
        pass

    while True:
        with target.open(check_source=False) as (config, entry):
            menu_heading = heading(entry) if entry else f"Explicit Configuration\nSource: {config.source_dir}"
        print("\nLinux Backup")
        print(menu_heading)
        for number, (_, label) in MENU.items():
            print(f"  {number}. {label}")
        try:
            choice = input("Choose an option (1-10): ").strip()
            if choice not in MENU:
                print("Invalid selection. Enter a number from 1 to 10.")
                continue
            command = MENU[choice][0]
            if command == "exit":
                print("Menu closed.")
                return False
            if command == "switch":
                return True
            if command == "manage":
                if target.identity is None:
                    print("Manage Profile requires a registered Backup Profile. Use Switch Profile to select one.")
                else:
                    manage_profile(registry, target.identity)
            elif command == "details":
                with target.open(check_source=False) as (current, latest):
                    show_details(current, latest)
            elif command == "baseline":
                with target.open() as (config, _):
                    replace = Repository(config).baseline_path.exists()
                if replace:
                    answer = input("Replace the current approved baseline? Type yes: ")
                    if answer.strip().lower() != "yes":
                        print("Baseline replacement cancelled.")
                        continue
                operate(command, replace=replace, reviewed=config)
            elif command == "restore":
                with target.open() as (config, latest):
                    run_operation(config, "snapshots", entry=latest, registry=registry)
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
                operate(command, reviewed=config, snapshot_id=identity, relative_file=filename, output_dir=directory)
            else:
                operate(command)
        except EOFError:
            print("\nMenu closed (end of input).")
            return False
        except (AppError, OSError) as exc:
            print(f"Error: {exc}", file=sys.stderr)


def profiles_command(registry, args):
    action = args["profile_command"]
    if action == "rename":
        rename_profile(registry, args["id"], args["name"])
        return 0
    if action == "move-storage":
        if not (args["yes"] or args["dry_run"] or sys.stdin.isatty()):
            raise AppError("Noninteractive storage moves require --yes to apply or --dry-run to preview.")
        key, destination = ("repository_dir", args["backup_dir"]) if args["backup_dir"] is not None else (
            "restore_dir", args["restore_dir"])
        entry, move, plan = review_move(registry, args["id"], key, destination, recover=not args["dry_run"])
        show_plan(registry, entry, move, plan)
        if plan is not None and not args["dry_run"]:
            if not args["yes"]:
                try:
                    confirmed = input("Apply this storage change? Type yes: ").strip().casefold() == "yes"
                except EOFError:
                    confirmed = False
                if not confirmed:
                    print("Storage change cancelled.")
                    return 0
            execute_move(registry, move, plan)
        return 0
    with operation(registry):
        entries = registry.entries()
        if action == "status":
            return overview(registry, entries)
        if action == "audit":
            targets = entries if args["all"] else registry.select_ids(args["ids"], entries)
            return audit_profiles(registry, targets, args["report"], entries=entries)
        if action != "add":
            show_profiles(entries)
            return 0
    add_profile(registry)
    return 0


def setup(registry, path):
    def inspect(filename):
        no_symlinks(filename)
        canonical = filename.resolve()
        check_paths(registry.root, canonical, changing_settings=canonical == registry.legacy)
        if any(inside(canonical, item) for item in registry.metadata_paths if item != registry.legacy):
            raise AppError("Setup requires a legacy or explicit settings file outside managed profile settings.")
        if not filename.exists():
            return None
        plain_file(filename)
        return filename.read_bytes()

    def inspect_locked(filename):
        with operation(registry):
            return inspect(filename)

    def publish(filename, settings, original):
        with operation(registry), registry.write_lock():
            if inspect(filename) != original:
                raise AppError(f"Configuration changed at {filename} during setup. Review setup again.")
            config = validate_config(settings, filename)
            check_paths(registry.root, config.source_dir, config.repository_dir, config.restore_dir)
            guard_application_settings(registry, config.repository_dir, config.restore_dir)
            atomic_json(filename, settings, replace=original is not None)

    setup_config(path, inspect=inspect_locked, publish=publish)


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
        registry = ProfileRegistry()
        path = user_path(selected).absolute() if selected is not None else registry.legacy

        def select():
            return selector(registry, lambda profile_id: run_menu(Target(registry, profile_id, path)))

        if command == "profiles":
            return profiles_command(registry, args)
        if command in (None, "menu") and selected is None and identity is None:
            return select()
        if command == "setup":
            setup(registry, path)
            return 0
        target = Target(registry, identity, path)
        if command in (None, "menu"):
            if run_menu(target):
                return select()
        else:
            with target.open() as (config, entry):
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

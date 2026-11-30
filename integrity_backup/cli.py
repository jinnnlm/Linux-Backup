"""Argparse and numbered menu front ends for the same terminal operations."""
import argparse
import sys

from . import service
from .config import default_config_path, load_config, setup_config
from .errors import AppError, RepositoryBusy
from .paths import user_path
from .presentation import audit_text, save_report, skipped_text, status_text
from .repository import Repository, require_linux


def parser():
    """Define the commands accepted by both entry points."""
    command = argparse.ArgumentParser(
        description="Linux Backup — Linux File Integrity, Backup, and Recovery Utility",
        epilog="Run without a subcommand to open the numbered menu.",
    )
    command.add_argument(
        "--config",
        help="JSON config before the subcommand. Default: $XDG_CONFIG_HOME/linux-backup/config.json "
             "or ~/.config/linux-backup/config.json",
    )
    commands = command.add_subparsers(dest="command")

    def add(name, description):
        return commands.add_parser(name, help=description, description=description)

    add("menu", "Open the interactive numbered terminal menu")
    add("setup", "Create or deliberately replace the configuration interactively")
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
                  snapshot_id=None, relative_file=None, output_dir=None):
    """Dispatch and display an operation for either the menu or a command."""
    if command == "baseline":
        result = service.create_baseline(config, replace=replace)
        print(f"Trusted baseline saved: {len(result['files'])} regular files at {result['created_at']}")
        print(skipped_text(result["skipped"]))
    elif command == "audit":
        output = audit_text(service.audit(config))
        if report is not None:
            path = save_report(config, report, output)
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
}


def run_menu(config):
    """Prompt for choices and return to the menu after recoverable errors."""
    while True:
        print("\nLinux Backup")
        for number, (_, label) in MENU.items():
            print(f"  {number}. {label}")
        try:
            choice = input("Choose an option (1-7): ").strip()
            if choice not in MENU:
                print("Invalid selection. Enter a number from 1 to 7.")
                continue
            command = MENU[choice][0]
            if command == "exit":
                print("Menu closed.")
                return
            if command == "baseline":
                replace = Repository(config).baseline_path.exists()
                if replace:
                    answer = input("Replace the current approved baseline? Type yes: ")
                    if answer.strip().lower() != "yes":
                        print("Baseline replacement cancelled.")
                        continue
                run_operation(config, command, replace=replace)
            elif command == "restore":
                run_operation(config, "snapshots")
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
                run_operation(config, command, snapshot_id=identity, relative_file=filename, output_dir=directory)
            else:
                run_operation(config, command)
        except EOFError:
            print("\nMenu closed (end of input).")
            return
        except (AppError, OSError) as exc:
            print(f"Error: {exc}", file=sys.stderr)


def main(argv=None):
    """Select the interface and translate operational errors to exit codes."""
    # argparse handles help and reports syntax errors as exit 2 before config is read.
    args = vars(parser().parse_args(argv))
    try:
        require_linux()
        selected = args.pop("config")
        path = user_path(selected).absolute() if selected is not None else default_config_path()
        command = args["command"]
        if command == "setup":
            setup_config(path)
            return 0
        # Only an implicit menu with terminal input offers setup. Cron commands
        # must fail promptly when their config is missing.
        if command is None and sys.stdin.isatty() and not path.exists():
            print(f"Linux Backup needs a configuration. Expected file: {path}")
            if input("Run setup now? [y/N] ").strip().lower() not in ("y", "yes"):
                print("Setup cancelled. Run linux-backup setup when ready.")
                return 0
            config = setup_config(path)
            if config is None:
                return 0
        else:
            config = load_config(path)
        if command in (None, "menu"):
            run_menu(config)
        else:
            run_operation(config, **args)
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

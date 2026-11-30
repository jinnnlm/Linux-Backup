#!/usr/bin/env python3
"""Install Linux Backup in the current user's desktop application menu."""
import argparse
import os
from pathlib import Path
import shutil
import sys
import tempfile


MARKER = "# Managed by the Linux Backup launcher installer"


def executable_path(explicit):
    fallback = Path(os.environ.get("PIPX_BIN_DIR") or Path.home() / ".local/bin")
    path = Path(explicit or shutil.which("linux-backup") or fallback / "linux-backup").expanduser()
    if not path.is_absolute() or not path.is_file() or not os.access(path, os.X_OK):
        raise ValueError("Install Linux Backup with pipx or supply the absolute path to its executable.")
    if any(char in "=\x00\r\n\t" for char in str(path)):
        raise ValueError("The executable path contains characters unsupported by the desktop entry format.")
    # Keep the exposed pipx path, which survives package reinstalls. Do not resolve its symlink.
    return path


def desktop_value(value):
    return value.replace("\\", "\\\\")


def install_launcher(explicit=None):
    command = str(executable_path(explicit))
    data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share").expanduser()
    if not data_home.is_absolute():
        data_home = Path.home() / ".local/share"
    target = data_home / "applications/linux-backup.desktop"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink() or (target.exists() and (
            not target.is_file() or not target.read_text(encoding="utf-8").startswith(MARKER + "\n"))):
        raise ValueError(f"An unmanaged launcher already exists at {target}. Move it before installing.")

    # Exec quoting is parsed after desktop string escaping, so backslashes need
    # two layers. A doubled percent is a literal percent in an Exec argument.
    quoted = "".join("\\" + char if char in '\\"`$' else char for char in command)
    exec_value = desktop_value('"' + quoted.replace("%", "%%") + '"')
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                     prefix=".linux-backup-", delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(f"{MARKER}\n[Desktop Entry]\nType=Application\nName=Linux Backup\n"
                       "Comment=Audit files and recover verified backups\n"
                       f"Exec={exec_value}\nTryExec={desktop_value(command)}\n"
                       "Icon=utilities-terminal\nTerminal=true\nCategories=Utility;\n")
            file.close()
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", nargs="?", help="Absolute path to installed linux-backup")
    args = parser.parse_args()
    try:
        print(f"Launcher installed at {install_launcher(args.executable)}")
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

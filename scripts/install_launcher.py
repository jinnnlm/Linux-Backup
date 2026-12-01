#!/usr/bin/env python3
"""Install the app in the current user's desktop application menu."""
import argparse
from importlib.resources import files
import os
from pathlib import Path
import shutil
import sys
import tempfile

# Allow invocation by absolute path from outside the checkout.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
try:
    from integrity_backup import DESKTOP_ID, DISPLAY_NAME, ICON_RESOURCE, QT_APPLICATION_NAME, SUBTITLE
finally:
    sys.path.pop(0)

# Keep recognizing the marker already written by older installers.
MARKER = "# Managed by the Linux Backup launcher installer"


def executable_path(explicit):
    fallback = Path(os.environ.get("PIPX_BIN_DIR") or Path.home() / ".local/bin")
    if explicit:
        candidates = (explicit,)
    else:
        candidates = (candidate for name in ("traceback-gui", "linux-backup-gui")
                      for candidate in (fallback / name, shutil.which(name)) if candidate)
    for candidate in candidates:
        path = Path(candidate).expanduser()
        if path.is_absolute() and path.is_file() and os.access(path, os.X_OK):
            break
    else:
        raise ValueError('Install with pipx install ".[gui]" or supply the absolute path to traceback-gui.')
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
    target = data_home / "applications" / f"{DESKTOP_ID}.desktop"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink() or (target.exists() and (
            not target.is_file() or not target.read_text(encoding="utf-8").startswith(MARKER + "\n"))):
        raise ValueError(f"An unmanaged launcher already exists at {target}. Move it before installing.")

    # Use an app-owned persistent location for the full-size PNG.
    icon = data_home / DESKTOP_ID / ICON_RESOURCE
    if icon.parent.is_symlink() or icon.is_symlink():
        raise ValueError(f"Cannot install the icon through a symbolic link at {icon}.")
    if any(char in "\x00\r\n\t" for char in str(icon)):
        raise ValueError("The icon path contains characters unsupported by the desktop entry format.")
    asset = files("integrity_backup.gui").joinpath("resources", ICON_RESOURCE).read_bytes()
    icon.parent.mkdir(parents=True, exist_ok=True)
    publish(icon, asset)

    # Exec quoting is parsed after desktop string escaping, so backslashes need
    # two layers. A doubled percent is a literal percent in an Exec argument.
    quoted = "".join("\\" + char if char in '\\"`$' else char for char in command)
    exec_value = desktop_value('"' + quoted.replace("%", "%%") + '"')
    if "%" in command:
        # GIO looks up the first token before expanding %% to a literal percent.
        exec_value = "/usr/bin/env " + exec_value
    entry = (f"{MARKER}\n[Desktop Entry]\nType=Application\nName={DISPLAY_NAME}\n"
             f"Comment={SUBTITLE}\nStartupWMClass={QT_APPLICATION_NAME}\n"
             f"Exec={exec_value}\nTryExec={desktop_value(command)}\n"
             f"Icon={desktop_value(str(icon))}\nTerminal=false\nCategories=Utility;\n")
    publish(target, entry.encode("utf-8"))
    return target


def publish(target, content):
    with tempfile.NamedTemporaryFile(mode="wb", dir=target.parent, prefix=".linux-backup-", delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(content)
            file.close()
            temporary.replace(target)
        finally:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=f"Install {DISPLAY_NAME} in the current user's applications menu.")
    parser.add_argument("executable", nargs="?", help="Absolute path to an installed TraceBack GUI executable")
    args = parser.parse_args()
    try:
        print(f"Launcher installed at {install_launcher(args.executable)}")
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

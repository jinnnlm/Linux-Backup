"""Lazy desktop dispatch and actionable Linux platform diagnostics."""
import argparse
from importlib.util import find_spec
import os
import subprocess
import sys

from .. import DISPLAY_NAME
from ..errors import AppError


def launch(identity=None, filename=None):
    if find_spec("PySide6") is None:
        raise AppError('The desktop app requires PySide6. Install from the checkout with pipx install --force ".[gui]".')
    platform = os.environ.get("QT_QPA_PLATFORM", "").split(":")[0]
    if platform not in ("offscreen", "minimal") and not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        raise AppError("No graphical display is available. Launch from the Linux desktop or use an explicit command "
                       "such as traceback profiles status.")
    # A broken platform plugin can abort inside native Qt. Test startup in a
    # bounded child so the public command can report the diagnostic normally.
    env = os.environ.copy()
    if not platform and env.get("WAYLAND_DISPLAY") and env.get("XDG_SESSION_TYPE") != "x11":
        env["QT_QPA_PLATFORM"] = "wayland;xcb"
    try:
        probe = subprocess.run([sys.executable, "-m", __name__], capture_output=True, text=True, timeout=10, env=env)
    except subprocess.TimeoutExpired as exc:
        raise AppError("Qt startup timed out. Check the graphical session and Qt platform settings.") from exc
    if probe.returncode != 0:
        detail = (probe.stderr or probe.stdout).strip()
        raise AppError(f"Qt could not open the display or load its platform plugin. "
                       f"See the Qt troubleshooting steps in README.md.\n{detail}")
    if not platform and env.get("QT_QPA_PLATFORM"):
        os.environ["QT_QPA_PLATFORM"] = probe.stdout.strip()

    from .window import run

    return run(identity, filename)


def gui_entry(argv=None):
    """Expose only desktop selectors on the application-menu executable."""
    from ..cli import main

    parser = argparse.ArgumentParser(description=f"Open the {DISPLAY_NAME} desktop window.")
    context = parser.add_mutually_exclusive_group()
    context.add_argument("--profile", metavar="PROFILE_ID", help="Open a registered Backup Profile")
    context.add_argument("--config", metavar="PATH", help="Open an explicit configuration")
    args = parser.parse_args(argv)
    if args.profile is not None:
        return main(["--profile", args.profile, "gui"])
    if args.config is not None:
        return main(["--config", args.config, "gui"])
    return main(["gui"])


if __name__ == "__main__":
    import resource

    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    from PySide6.QtWidgets import QApplication

    probe_app = QApplication([])
    print(probe_app.platformName())

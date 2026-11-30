"""Configuration is resolved relative to its JSON file, never cron's cwd."""
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import shlex

from .errors import AppError
from .manifests import atomic_json
from .paths import disjoint, no_symlinks, user_path

DEFAULT_MINIMUM_FREE_MIB = 100
DEFAULT_OVERDUE_HOURS = 26


@dataclass(frozen=True)
class Config:
    source_dir: Path
    repository_dir: Path
    restore_dir: Path | None = None
    minimum_free_mib: float = DEFAULT_MINIMUM_FREE_MIB
    overdue_hours: float = DEFAULT_OVERDUE_HOURS


def default_config_path() -> Path:
    """Use the user's XDG configuration directory, independent of cwd."""
    root = os.environ.get("XDG_CONFIG_HOME")
    if root:
        candidate = user_path(os.path.expandvars(root))
        if candidate.is_absolute():
            return candidate / "linux-backup/config.json"
    return Path.home() / ".config/linux-backup/config.json"


def load_config(filename: str | Path, *, check_source=True) -> Config:
    """Read JSON from a regular file and report how to create a missing config."""
    path = user_path(filename).absolute()
    try:
        if not path.is_file():
            if path.exists():
                raise AppError(f"Configuration path is not a regular file: {path}")
            raise FileNotFoundError(path)
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise AppError(f"Configuration is missing at {path}. Create it with "
                       f"linux-backup --config {shlex.quote(str(path))} setup.") from exc
    except (OSError, ValueError) as exc:
        raise AppError(f"Cannot read configuration {path}: {exc}") from exc
    return validate_config(raw, path, check_source=check_source)


def validate_config(raw, path: Path, *, check_source=True) -> Config:
    """Validate parsed or interactive values relative to the config file."""
    if not isinstance(raw, dict):
        raise AppError("Configuration must be a JSON object.")

    def directory(key, required=True):
        value = raw.get(key)
        if value is None and not required:
            return None
        if not isinstance(value, str) or not value.strip() or "\x00" in value:
            raise AppError(f"Configuration {key} must be a nonempty path string.")
        candidate = user_path(value)
        if not candidate.is_absolute():
            candidate = path.parent / candidate
        # Check before resolve(), otherwise resolve would hide a symlink escape.
        no_symlinks(candidate.absolute())
        candidate = candidate.resolve()
        if candidate.exists() and not candidate.is_dir():
            raise AppError(f"Configuration {key} is not a directory: {candidate}")
        return candidate

    def number(key, default, positive=False):
        value = raw.get(key, default)
        # Reject bools and non-finite floats. Python ints are always finite, even
        # if too large to convert to a float for math.isfinite().
        if type(value) not in (int, float):
            raise AppError(f"Configuration {key} must be a finite number.")
        if isinstance(value, float) and not math.isfinite(value):
            raise AppError(f"Configuration {key} must be a finite number.")
        if value < 0 or (positive and value == 0) or value > 1e12:
            minimum = "greater than zero" if positive else "nonnegative"
            raise AppError(f"Configuration {key} must be {minimum} and at most 1e12.")
        return value

    source = directory("source_dir")
    repository = directory("repository_dir")
    restore = directory("restore_dir", required=False)
    if check_source:
        require_source(source)
    if not disjoint(source, repository):
        raise AppError("source_dir and repository_dir must be outside and disjoint from each other.")
    if restore and (not disjoint(restore, source) or not disjoint(restore, repository)):
        raise AppError("restore_dir must be outside and disjoint from the source and repository.")
    return Config(
        source_dir=source,
        repository_dir=repository,
        restore_dir=restore,
        minimum_free_mib=number("minimum_free_mib", DEFAULT_MINIMUM_FREE_MIB),
        overdue_hours=number("overdue_hours", DEFAULT_OVERDUE_HOURS, positive=True),
    )


def require_source(source: Path):
    """Check availability without walking or hashing the source."""
    if not source.is_dir():
        raise AppError(f"Source directory is missing or unavailable: {source}")
    if not os.access(source, os.R_OK | os.X_OK):
        raise AppError(f"Cannot read or search the source directory: {source}. Check directory permissions.")


def setup_config(path: Path) -> Config | None:
    """Collect and validate a config, then replace it only after confirmation."""
    no_symlinks(path)
    replacing = path.exists()
    if replacing:
        if not path.is_file():
            raise AppError(f"Configuration path is not a regular file: {path}")
        if input(f"Replace the configuration at {path}? Type yes: ").strip().lower() != "yes":
            print("Setup cancelled.")
            return None

    print(f"Linux Backup setup. Relative directory paths start at {path.parent}.")
    raw = {
        "source_dir": input("Existing source directory: "),
        "repository_dir": input("Separate backup repository: "),
        "restore_dir": input("Separate restore output folder: "),
    }
    for key, label, default in (
        ("minimum_free_mib", "Minimum free space (MiB)", DEFAULT_MINIMUM_FREE_MIB),
        ("overdue_hours", "Overdue after (hours)", DEFAULT_OVERDUE_HOURS),
    ):
        answer = input(f"{label} [{default}]: ").strip()
        try:
            raw[key] = float(answer) if answer else default
        except ValueError as exc:
            raise AppError(f"{label} must be a number.") from exc
    config = validate_config(raw, path)
    # Save resolved paths so future runs stay independent of the working directory.
    raw.update(source_dir=str(config.source_dir), repository_dir=str(config.repository_dir),
               restore_dir=str(config.restore_dir))
    try:
        atomic_json(path, raw, replace=replacing)
    except FileExistsError as exc:
        raise AppError(f"Configuration appeared at {path} during setup. Rerun setup to confirm replacement.") from exc
    print(f"Configuration saved to {path}")
    return config

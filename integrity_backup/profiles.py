"""Stable Backup Profile identities, settings, and storage isolation."""
from contextlib import contextmanager
from dataclasses import dataclass
import os
from pathlib import Path
import re
import unicodedata
from uuid import uuid4

from .config import default_config_path, load_config, validate_config
from .coordination import HISTORY, LOCK, PENDING, check_paths
from .errors import AppError, RepositoryBusy
from .manifests import atomic_json, read_json
from .paths import disjoint, no_symlinks
from .repository import Repository

PATH_KEYS = ("source_dir", "repository_dir", "restore_dir")


def profile_name(value):
    """Return a readable name without terminal control or formatting characters."""
    if not isinstance(value, str) or any(unicodedata.category(ch)[0] == "C" or ch in "\u2028\u2029" for ch in value):
        raise AppError("Backup Profile names cannot contain control characters.")
    name = value.strip()
    if not name or len(name) > 80:
        raise AppError("Enter a Backup Profile name of 1 to 80 characters.")
    return name


def name_key(name):
    return " ".join(unicodedata.normalize("NFKC", name).casefold().split())


def storage_prefix(name: str) -> str:
    """Derive a safe ASCII prefix of at most 48 characters from a display name."""
    # NFKD preserves the ASCII bases of accented letters. Treat runs of
    # punctuation and other non-ASCII characters as separators, including slashes.
    normalized = unicodedata.normalize("NFKD", name)
    unmarked = "".join(ch for ch in normalized if not unicodedata.category(ch).startswith("M"))
    prefix = re.sub(r"[^A-Za-z0-9]+", "-", unmarked).strip("-")
    return prefix[:48].rstrip("-") or "Profile"


def new_id():
    return uuid4().hex[:12]


def suggested_storage(name, identity):
    """Suggest a per-profile leaf using the user label and full stable ID."""
    folder = f"{storage_prefix(name)}-{identity}"
    return (Path.home() / "Backups/LinuxBackup" / folder,
            Path.home() / "Recovered/LinuxBackup" / folder)


def path_values(config):
    return tuple(getattr(config, key) for key in PATH_KEYS)


def settings(config):
    return {
        **{key: str(path) if path is not None else None for key, path in zip(PATH_KEYS, path_values(config))},
        "minimum_free_mib": config.minimum_free_mib,
        "overdue_hours": config.overdue_hours,
    }


@dataclass(frozen=True)
class Profile:
    id: str
    name: str
    source: Path
    repository: Path
    restore: Path | None

    @property
    def paths(self):
        return self.source, self.repository, self.restore

    def record(self):
        return {"id": self.id, "name": self.name, **{
            key: str(path) if path is not None else None for key, path in zip(PATH_KEYS, self.paths)
        }}


class ProfileRegistry:
    """Store an atomic catalog and one standard config per stable ID."""

    def __init__(self):
        self.legacy = default_config_path()
        no_symlinks(self.legacy.parent)
        self.legacy = self.legacy.parent.resolve() / self.legacy.name
        self.root = self.legacy.parent
        self.catalog = self.root / "profiles.json"

    def config_path(self, identity):
        if not isinstance(identity, str) or not re.fullmatch(r"default|[a-f0-9]{12}", identity):
            raise AppError(f"Invalid Backup Profile ID: {identity!r}. Run linux-backup profiles to list IDs.")
        return self.root / "profiles" / f"{identity}.json"

    @property
    def metadata_paths(self):
        return (self.legacy, self.catalog, *(self.root / name for name in
                (".profiles.lock", "profiles", "gui-preferences.ini", LOCK, PENDING, HISTORY)))

    def entries(self):
        """Read a stable list without touching profile sources or backup data."""
        no_symlinks(self.catalog)
        if not self.catalog.exists():
            return []
        try:
            data = read_json(self.catalog)
            if type(data.get("version")) is not int or data["version"] != 1 or not isinstance(data.get("profiles"), list):
                raise AppError("Expected version 1 with a profiles list.")
            entries = []
            for item in data["profiles"]:
                if not isinstance(item, dict):
                    raise AppError("Expected a Backup Profile record.")
                identity = item.get("id")
                self.config_path(identity)
                name = profile_name(item.get("name"))
                paths = []
                for key in PATH_KEYS:
                    value = item.get(key)
                    if key == "restore_dir" and value is None:
                        paths.append(None)
                        continue
                    # Catalog anchors are lexical here. A drive may be offline or
                    # replaced with a symlink, which affects that profile only.
                    if (not isinstance(value, str) or not Path(value).is_absolute()
                            or "\0" in value or os.path.normpath(value) != value):
                        raise AppError(f"Invalid canonical {key} in Backup Profile {identity}.")
                    paths.append(Path(value))
                entry = Profile(identity, name, *paths)
                self._check_isolation(entry, entries)
                entries.append(entry)
        except (AppError, OSError) as exc:
            raise AppError(f"Invalid Backup Profile catalog {self.catalog}: {exc}") from exc
        return sorted(entries, key=lambda entry: (name_key(entry.name), entry.id))

    def _check_isolation(self, entry, entries):
        paths = [path for path in entry.paths if path is not None]
        for index, path in enumerate(paths):
            if any(not disjoint(path, other) for other in (*self.metadata_paths, *paths[:index])):
                raise AppError(f"Unsafe overlap with Backup Profile paths or application settings: {path}")
        for other in entries:
            if entry.id == other.id:
                raise AppError(f"Backup Profile ID {entry.id} already exists.")
            if entry.source == other.source:
                raise AppError(f"Source already registered as {other.name} [{other.id}]: {other.source}")
            if name_key(entry.name) == name_key(other.name):
                raise AppError(f"Backup Profile name already used by {other.name} [{other.id}].")
            for path in paths:
                if any(p is not None and not disjoint(path, p) for p in other.paths):
                    raise AppError(f"Unsafe overlap with Backup Profile {other.name} [{other.id}]: {path}")

    @contextmanager
    def write_lock(self):
        """Serialize catalog publication and report finalization, never a scan."""
        import fcntl

        no_symlinks(self.root)
        self.root.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.root / ".profiles.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise RepositoryBusy("Backup Profile catalog is busy. Retry shortly.") from exc
            yield
        finally:
            os.close(fd)

    def find(self, identity):
        return self.select_ids([identity], self.entries())[0]

    def select_ids(self, identities, entries):
        """Resolve the complete selection before evaluating any profile."""
        by_id = {entry.id: entry for entry in entries}
        requested = list(dict.fromkeys(identities))
        unknown = [identity for identity in requested if identity not in by_id]
        if unknown:
            raise AppError(f"Unknown Backup Profile ID(s): {', '.join(unknown)}. Run linux-backup profiles.")
        return [by_id[identity] for identity in requested]

    def load(self, entry, *, check_source=True):
        path = self.config_path(entry.id)
        no_symlinks(path)
        config = load_config(path, check_source=check_source)
        if path_values(config) != entry.paths:
            raise AppError("Backup Profile paths differ from the catalog. Restore the registered paths before use.")
        return config

    def _publish(self, entry, config, entries):
        self._check_registration(entry, config, entries)
        # Readers see the catalog entry only after the complete config exists.
        # A failed catalog write may leave an unlisted settings file, never a
        # dangling catalog entry. A retry uses another generated ID.
        target = self.config_path(entry.id)
        atomic_json(target, settings(config), replace=False)
        atomic_json(self.catalog, {"version": 1, "profiles": [p.record() for p in (*entries, entry)]})

    def _check_registration(self, entry, config, entries):
        self._check_isolation(entry, entries)
        check_paths(self.root, *entry.paths, changing_settings=True)
        Repository(config).check_identity()

    def preview_add(self, identity, name, config):
        """Check a proposed registration without publishing settings."""
        self.config_path(identity)
        entry = Profile(identity, profile_name(name), *path_values(config))
        self._check_registration(entry, config, self.entries())
        return entry

    def add(self, identity, name, config):
        with self.write_lock():
            config = validate_config(settings(config), self.config_path(identity))
            entry = Profile(identity, profile_name(name), *path_values(config))
            self._publish(entry, config, self.entries())
        return entry

    def register_legacy(self):
        """Copy valid legacy settings once, while retaining all existing data paths."""
        entries = self.entries()
        if any(entry.id == "default" for entry in entries):
            return None
        if not self.legacy.exists() and not self.legacy.is_symlink():
            return None
        with self.write_lock():
            entries = self.entries()
            # Resolve relative paths from the legacy config and serialize under
            # the same lock that protects replacement through setup.
            config = load_config(self.legacy)
            if any(entry.id == "default" or entry.source == config.source_dir for entry in entries):
                return None
            entry = Profile("default", "Default", *path_values(config))
            # Recover an exact orphaned legacy config if publication was interrupted.
            target = self.config_path(entry.id)
            no_symlinks(target)
            if target.exists() and read_json(target) == settings(config):
                self._check_isolation(entry, entries)
                check_paths(self.root, *entry.paths, changing_settings=True)
                Repository(config).check_identity()
                atomic_json(self.catalog, {"version": 1, "profiles": [p.record() for p in (*entries, entry)]})
            else:
                self._publish(entry, config, entries)
            return entry

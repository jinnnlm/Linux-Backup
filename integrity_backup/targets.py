"""Shared guarded target resolution for desktop and terminal operations."""
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from .config import load_config, require_source
from .coordination import check_paths, pending_record
from .errors import AppError
from .management import operation, recovery_notice
from .paths import disjoint, no_symlinks, user_path
from .profiles import ProfileRegistry

def guard_output(registry, value):
    path = user_path(value).absolute()
    no_symlinks(path)
    path = path.resolve()
    check_paths(registry.root, path)
    guard_application_settings(registry, path)


def guard_application_settings(registry, *paths):
    if any(path is not None and not disjoint(path, item) for path in paths for item in registry.metadata_paths):
        raise AppError("Repository and output paths must be separate from application settings.")



@dataclass(frozen=True)
class Target:
    registry: ProfileRegistry
    identity: str | None
    filename: Path

    @contextmanager
    def open(self, *, check_source=True, notify=recovery_notice):
        """Resolve the target while holding the lock for the full path use."""
        registry = self.registry
        with operation(registry, notify=notify):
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


"""Noninteractive desktop requests backed by the same engine and locks as the CLI."""
from dataclasses import dataclass
from pathlib import Path

from . import management, service
from .config import Config, require_source, validate_config
from .errors import AppError
from .manifests import parse_time, utc_now
from .paths import user_path
from .presentation import save_report
from .profiles import Profile, ProfileRegistry
from .repository import Repository
from .reviews import (Observation, guard_restore_output, load_review_profile, observe_audit,
                      observation_report, save_profile_report)
from .targets import Target, guard_output

EXPLICIT = "explicit"


@dataclass(frozen=True)
class BackupEvent:
    time: str
    entry: Profile
    verified: bool
    snapshot_id: str | None
    error: str | None = None

    @property
    def kind(self):
        return "Backup verified" if self.verified else "Backup failed"


@dataclass(frozen=True)
class ProfileStatus:
    entry: Profile
    config: Config | None = None
    metadata: dict | None = None
    issues: tuple[str, ...] = ()
    activity: tuple[BackupEvent, ...] = ()

    @property
    def recent(self):
        data = self.metadata
        return bool(data and data["latest"] and not data["overdue"])

    @property
    def health(self):
        data = self.metadata
        if data is None:
            return "Unavailable"
        if data["attempt"] and data["attempt"]["outcome"] == "failed":
            return "Latest attempt failed"
        if not data["latest"]:
            return "No backup yet"
        if data["overdue"]:
            return "Overdue"
        if data["low_space"]:
            return "Low free space"
        if self.issues:
            return "Needs attention"
        return "Recent backup"


@dataclass(frozen=True)
class Overview:
    profiles: tuple[ProfileStatus, ...]
    refreshed: str
    notices: tuple[str, ...]

    @property
    def activity(self):
        events = (event for status in self.profiles for event in status.activity)
        return sorted(events, key=lambda event: parse_time(event.time), reverse=True)[:8]


@dataclass(frozen=True)
class BaselineReview:
    entry: Profile
    config: Config
    revision: tuple


@dataclass(frozen=True)
class RestoreReview:
    entry: Profile
    config: Config
    snapshot: dict
    file: str
    directory: Path
    output: Path
    approved_at: str | None


def _ignore_notice(message):
    pass


class DesktopSession:
    """Resolve fresh settings for each action, including requests accepted after a dialog."""

    def __init__(self, filename=None, *, registry=None):
        self.registry = registry or ProfileRegistry()
        self.filename = user_path(filename).absolute() if filename is not None else None

    @property
    def explicit(self):
        return self.filename is not None

    def target(self, identity):
        if identity is None:
            raise AppError("Select a profile to continue.")
        if (identity == EXPLICIT) != self.explicit:
            raise AppError("The selected profile belongs to a different application context.")
        return Target(self.registry, None if self.explicit else identity, self.filename or self.registry.legacy)

    def _entry(self, config, entry):
        return entry or Profile(EXPLICIT, "Explicit configuration", config.source_dir,
                                config.repository_dir, config.restore_dir)

    def _registered(self):
        if self.explicit:
            raise AppError("Switch to registered Backup Profiles to manage the catalog.")

    def _inspect(self, entry, config):
        issues = []
        try:
            require_source(config.source_dir)
        except (AppError, OSError) as exc:
            issues.append(str(exc))
        try:
            data = service.status(config, recent=3)
        except (AppError, OSError) as exc:
            return ProfileStatus(entry, config, issues=(*issues, str(exc)))
        latest = data["latest"]
        if not latest:
            issues.append("No verified backup yet.")
        elif data["overdue"]:
            issues.append("The verified backup is overdue.")
        if not data["baseline_time"]:
            issues.append(data["baseline_state"])
        if data["low_space"]:
            issues.append(f"Only {data['free_mib']:,.1f} MiB available on this repository filesystem.")
        if data["attempt"] and data["attempt"]["outcome"] == "failed":
            issues.append(f"Latest backup attempt failed: {data['attempt']['error']}")
        events = [BackupEvent(time, entry, True, snapshot) for time, snapshot in data["recent"]]
        try:
            events.extend(BackupEvent(attempt["time"], entry, False, attempt.get("snapshot_id"), attempt["error"])
                          for attempt in Repository(config).recent_attempts(5) if attempt["outcome"] == "failed")
        except (AppError, OSError) as exc:
            issues.append(f"Recent activity could not be read: {exc}")
        # Keep only the metadata used by the front end. The snapshot's file list
        # is loaded separately on request rather than carried through Overview.
        if latest:
            data["latest"] = {key: latest[key] for key in ("id", "created_at")}
        return ProfileStatus(entry, config, data, tuple(issues), tuple(events))

    def overview(self, *, first=False):
        """Read real metadata without traversing or hashing a live source."""
        notices = []
        if self.explicit:
            with self.target(EXPLICIT).open(check_source=False, notify=notices.append) as (config, entry):
                status = self._inspect(self._entry(config, entry), config)
            return Overview((status,), utc_now(), tuple(notices))
        rows = []
        with management.operation(self.registry, notify=notices.append):
            if first:
                try:
                    legacy = self.registry.register_legacy()
                    if legacy:
                        notices.append(f"Registered the existing legacy configuration as {legacy.name}.")
                except (AppError, OSError) as exc:
                    notices.append(f"Legacy configuration was not registered: {exc}")
            for entry in self.registry.entries():
                try:
                    config = load_review_profile(self.registry, entry, check_source=False)
                    rows.append(self._inspect(entry, config))
                except (AppError, OSError) as exc:
                    rows.append(ProfileStatus(entry, issues=(str(exc),)))
        return Overview(tuple(rows), utc_now(), tuple(notices))

    def preview_add(self, identity, name, values):
        self._registered()
        with management.operation(self.registry, notify=_ignore_notice):
            config = validate_config(values, Path.cwd() / "config.json")
            return self.registry.preview_add(identity, name, config), config

    def add(self, entry, config):
        self._registered()
        with management.operation(self.registry, notify=_ignore_notice):
            return self.registry.add(entry.id, entry.name, config)

    def review_baseline(self, identity):
        with self.target(identity).open(notify=_ignore_notice) as (config, entry):
            repository = Repository(config)
            repository.check_identity()
            return BaselineReview(self._entry(config, entry), config, service.baseline_revision(repository))

    def baseline(self, review):
        with self.target(review.entry.id).open(notify=_ignore_notice) as (config, _):
            self._unchanged(config, review.config)
            return service.create_baseline(config, replace=bool(review.revision), expected_revision=review.revision)

    def backup(self, identity):
        with self.target(identity).open(notify=_ignore_notice) as (config, entry):
            record = service.backup(config)
            return self._entry(config, entry), record["id"], record["created_at"]

    def audit(self, identities):
        """Evaluate only the requested profiles, preserving independent failures."""
        identities = tuple(dict.fromkeys(identities))
        if not identities:
            raise AppError("Select at least one profile to audit.")
        if self.explicit:
            # Construct a context even when the explicit source is unavailable.
            with self.target(EXPLICIT).open(check_source=False, notify=_ignore_notice) as (config, entry):
                if identities != (EXPLICIT,):
                    raise AppError("Only the explicit configuration is available here.")
                def load(_):
                    require_source(config.source_dir)
                    return config
                return (observe_audit(self._entry(config, entry), load),)
        with management.operation(self.registry, notify=_ignore_notice):
            targets = self.registry.select_ids(identities, self.registry.entries())
            results = []
            try:
                for entry in targets:
                    results.append(observe_audit(entry, lambda target: load_review_profile(self.registry, target)))
            except KeyboardInterrupt:
                now = utc_now()
                results.extend(Observation(entry, now, now, incomplete=True) for entry in targets[len(results):])
            return tuple(results)

    def export(self, observations, filename):
        if not observations:
            raise AppError("Run an audit before exporting a report.")
        content = observation_report(observations)
        if self.explicit:
            with self.target(EXPLICIT).open(check_source=False, notify=_ignore_notice) as (config, _):
                guard_output(self.registry, filename)
                return save_report(config, filename, content)
        with management.operation(self.registry, notify=_ignore_notice):
            return save_profile_report(self.registry, filename, content)

    def snapshots(self, identity):
        with self.target(identity).open(check_source=False, notify=_ignore_notice) as (config, _):
            return tuple((item["id"], item["created_at"], len(item["files"]))
                         for item in Repository(config).snapshots())

    def files(self, identity, snapshot):
        return tuple(item[0] for item in self.recorded_files(identity, snapshot))

    def recorded_files(self, identity, snapshot):
        """Expose original manifest values for file details without scanning."""
        with self.target(identity).open(check_source=False, notify=_ignore_notice) as (config, _):
            manifest = Repository(config).snapshot(snapshot)["files"]
            return tuple((path, meta["sha256"], meta["mode"], meta.get("size"))
                         for path, meta in sorted(manifest.items()))

    def restore_context(self, identity, snapshot, file, observation=None):
        """Bind the restore dialog to an exact snapshot/file and, if applicable, approval."""
        with self.target(identity).open(notify=_ignore_notice) as (config, entry):
            if observation is not None:
                self._unchanged(config, observation.config)
                approved = observation.result["baseline_time"]
                self._check_approval(config, approved)
                if not any(change["path"] == file and change["snapshot_id"] == snapshot
                           for change in observation.result["changes"]):
                    raise AppError("This audit did not find an approved version in the selected snapshot.")
            else:
                approved = None
            record = Repository(config).snapshot(snapshot)
            if file not in record["files"]:
                raise AppError(f"File is not recorded in this snapshot: {file}")
            return self._entry(config, entry), config, record, file, approved

    def review_restore(self, context, directory):
        entry, reviewed, snapshot, file, approved = context
        with self.target(entry.id).open(notify=_ignore_notice) as (config, current):
            self._unchanged(config, reviewed)
            self._check_approval(config, approved)
            guard_output(self.registry, directory)
            if current:
                guard_restore_output(self.registry, current, directory)
            output_dir, output = service.restore_destination(config, file, directory)
            return RestoreReview(self._entry(config, current), config, snapshot, file, output_dir, output, approved)

    def restore(self, review):
        with self.target(review.entry.id).open(notify=_ignore_notice) as (config, current):
            self._unchanged(config, review.config)
            self._check_approval(config, review.approved_at)
            guard_output(self.registry, review.directory)
            if current:
                guard_restore_output(self.registry, current, review.directory)
            saved = Repository(config).snapshot(review.snapshot["id"])
            if saved != review.snapshot:
                raise AppError("The snapshot manifest changed since review. Select and review it again.")
            return service.restore(config, saved["id"], review.file, review.directory)

    def rename(self, entry, name):
        self._registered()
        messages = []
        management.rename_profile(self.registry, entry.id, name, reviewed=entry.name,
                                  announce=messages.append, notify=_ignore_notice)
        return messages[0]

    def review_move(self, identity, key, folder):
        self._registered()
        return management.review_move(self.registry, identity, key, folder, notify=_ignore_notice)

    def move(self, move, plan):
        self._registered()
        management.execute_move(self.registry, move, plan, announce=_ignore_notice, notify=_ignore_notice)
        return move.new

    @staticmethod
    def _unchanged(current, reviewed):
        if current != reviewed:
            raise AppError("The profile paths or thresholds changed since review. Refresh and review again.")

    @staticmethod
    def _check_approval(config, approved):
        if approved is not None and Repository(config).baseline()["created_at"] != approved:
            raise AppError("The approved baseline changed after this audit. Run the audit again.")

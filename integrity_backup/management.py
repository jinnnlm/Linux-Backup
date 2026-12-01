"""Review, publish, and recover one registered profile's storage change."""
from contextlib import ExitStack, contextmanager
import ctypes
from dataclasses import asdict, dataclass, replace
import errno
import json
import os
from pathlib import Path
import shutil
import stat
import sys
from uuid import uuid4

from .config import Config, load_config
from .coordination import (HISTORY, PENDING, Relocation, canonical_path, check_paths, durable_remove,
                           durable_text, file_text, json_text, operation_lock, pending_record,
                           relocation_history, sync_directory)
from .errors import AppError, RepositoryBusy
from .paths import disjoint, no_symlinks, open_directory, plain_file, snapshot_id, user_path
from .profiles import PATH_KEYS, profile_name, storage_prefix
from .repository import Repository

LABELS = {"repository_dir": "Backup repository", "restore_dir": "Restore destination"}
RENAME_NOREPLACE = 1


def _object(text):
    try:
        data = json.loads(text)
    except (TypeError, ValueError) as exc:
        raise AppError("Invalid JSON in profile or relocation settings.") from exc
    if not isinstance(data, dict):
        raise AppError("Expected a JSON object in profile or relocation settings.")
    return data


def _row(catalog, identity):
    """Find exactly one raw row so edits retain unknown fields and other rows."""
    rows = catalog.get("profiles")
    if type(catalog.get("version")) is not int or catalog["version"] != 1 or not isinstance(rows, list):
        raise AppError("Invalid Backup Profile catalog format.")
    indexes = [i for i, row in enumerate(rows) if isinstance(row, dict) and row.get("id") == identity]
    if len(indexes) != 1:
        raise AppError(f"Expected one catalog entry for profile [{identity}].")
    index = indexes[0]
    return index, rows[index]


def recovery_notice(message):
    print(message, file=sys.stderr)


def rename_profile(registry, identity, name, *, reviewed=None, announce=print, notify=recovery_notice):
    """Change only the catalog label, using the same normalized checks as add."""
    name = profile_name(name)
    with operation(registry, notify=notify), registry.write_lock():
        check_paths(registry.root, changing_settings=True)
        entries = registry.entries()
        entry = registry.select_ids([identity], entries)[0]
        if reviewed is not None and entry.name != reviewed:
            raise AppError("The display name changed while you were reviewing it. Review the rename again.")
        registry._check_isolation(replace(entry, name=name), [other for other in entries if other.id != identity])
        if name != entry.name:
            catalog = _object(file_text(registry.catalog))
            index, row = _row(catalog, identity)
            catalog["profiles"][index] = {**row, "name": name}
            durable_text(registry.catalog, json_text(catalog))
            announce(f"Renamed {entry.name} to {name} [{identity}]. Storage paths are unchanged.")
        else:
            announce(f"Display name is already {name} [{identity}].")


@dataclass(frozen=True)
class Plan:
    row: dict
    config: str
    alias: str | None
    inode: tuple | None
    parents: tuple
    snapshots: tuple

    @classmethod
    def read(cls, raw, move, registry):
        """Validate journal contents before using them to reconcile any paths."""
        if not isinstance(raw, dict):
            raise AppError("Missing relocation plan.")
        row = raw.get("row")
        if not isinstance(row, dict) or row.get("id") != move.identity:
            raise AppError("Relocation plan has an invalid catalog entry.")
        profile_name(row.get("name"))
        source = canonical_path(row.get("source_dir"))
        storage = [canonical_path(row.get(key), optional=key == "restore_dir") for key in LABELS]
        if canonical_path(row.get(move.key), optional=move.key == "restore_dir") != move.old:
            raise AppError("Relocation plan and previous catalog path disagree.")
        remaining = [path for key, path in zip(LABELS, storage) if key != move.key and path is not None]
        paths = [source, *remaining, move.new]
        if move.old is not None:
            paths.append(move.old)
        for index, path in enumerate(paths):
            if any(not disjoint(path, other) for other in (*registry.metadata_paths, *paths[:index])):
                raise AppError("Relocation plan contains overlapping paths.")
        if not disjoint(move.new, registry.root):
            raise AppError("Relocation plan places new storage inside application settings.")
        config = raw.get("config")
        alias = raw.get("alias")
        if _saved_paths(config, registry.config_path(move.identity)) != dict(zip(PATH_KEYS, [source, *storage])):
            raise AppError("Relocation plan and previous profile configuration disagree.")
        if alias is not None:
            alias_paths = _saved_paths(alias, registry.legacy)
            if alias_paths[move.key] != move.old or alias_paths["source_dir"] != source:
                raise AppError("Relocation plan contains a conflicting legacy alias.")
            if any(path is not None and not disjoint(move.new, path) for path in alias_paths.values()):
                raise AppError("Relocation plan overlaps legacy settings paths.")
        inode = raw.get("inode")
        if inode is None and move.key == "repository_dir":
            raise AppError("Relocation plan lacks a repository inode.")
        parents = raw.get("parents")
        if not isinstance(parents, list) or len(parents) != (2 if inode is not None else 1):
            raise AppError("Relocation plan lacks directory parent identities.")
        snapshots = raw.get("snapshots")
        if not isinstance(snapshots, list) or (move.key != "repository_dir" and snapshots):
            raise AppError("Invalid snapshots in relocation plan.")
        return cls(row, config, alias, _valid_inode(inode) if inode is not None else None,
                   tuple(_valid_inode(parent) for parent in parents), tuple(snapshot_id(s) for s in snapshots))


def _saved_paths(content, filename):
    """Compare saved path values lexically, even while a directory is in transit."""
    raw = _object(content)
    paths = {}
    for key in PATH_KEYS:
        value = raw.get(key)
        if value is None and key == "restore_dir":
            paths[key] = None
            continue
        if not isinstance(value, str) or not value.strip():
            raise AppError(f"Invalid {key} in saved configuration {filename}.")
        candidate = user_path(value)
        if not candidate.is_absolute():
            candidate = filename.parent / candidate
        paths[key] = canonical_path(os.path.normpath(candidate))
    return paths


def _valid_inode(value):
    if not isinstance(value, list) or len(value) != 2 or any(type(n) is not int or n < 0 for n in value):
        raise AppError("Invalid directory identity in relocation plan.")
    return tuple(value)


def _inode(info):
    return info.st_dev, info.st_ino


def _path_stat(path):
    if path is not None:
        no_symlinks(path.parent)
        try:
            return path.lstat()
        except FileNotFoundError:
            pass
    return None


def _directory_identity(path):
    info = _path_stat(path)
    return _inode(info) if info is not None and stat.S_ISDIR(info.st_mode) else None


def _writable_directory(path):
    no_symlinks(path)
    if not path.is_dir() or not os.access(path, os.W_OK | os.X_OK):
        raise AppError(f"Directory must already exist and be writable and searchable: {path}")
    return path.stat()


def _writable_entry(path, parent):
    if stat.S_IMODE(parent.st_mode) & stat.S_ISVTX:
        info = _path_stat(path)
        if info is not None and os.geteuid() not in (0, parent.st_uid, info.st_uid):
            raise AppError(f"Directory permissions prevent changing this entry: {path}")


def _supported_rename():
    try:
        function = ctypes.CDLL(None, use_errno=True).renameat2
    except AttributeError as exc:
        raise AppError("This Linux system lacks renameat2, required for a safe no-overwrite move.") from exc
    function.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    function.restype = ctypes.c_int
    return function


def _rename_directory(old, new, expected, parent_ids):
    """Use Linux RENAME_NOREPLACE; a competing destination always survives."""
    renameat2 = _supported_rename()
    with ExitStack() as stack:
        parents = {}
        for path in (old.parent, new.parent):
            if path not in parents:
                parents[path] = open_directory(Path("/"), path.parts[1:])
                stack.callback(os.close, parents[path])
        old_fd, new_fd = parents[old.parent], parents[new.parent]
        if tuple(_inode(os.fstat(fd)) for fd in (old_fd, new_fd)) != parent_ids:
            raise AppError(f"A storage parent changed before rename: {old.parent} or {new.parent}")
        info = os.stat(old.name, dir_fd=old_fd, follow_symlinks=False)
        if not stat.S_ISDIR(info.st_mode) or _inode(info) != expected:
            raise AppError(f"Storage directory changed before rename: {old}")
        if renameat2(old_fd, os.fsencode(old.name), new_fd, os.fsencode(new.name), RENAME_NOREPLACE) != 0:
            error = ctypes.get_errno()
            if error == errno.EEXIST:
                raise AppError(f"Destination already exists: {new}. Choose a new directory.")
            if error == errno.EXDEV:
                raise AppError("Storage must stay on the same filesystem. No files were copied.")
            if error in (errno.ENOSYS, errno.EINVAL, errno.EOPNOTSUPP):
                raise AppError("This filesystem does not support the required no-overwrite directory rename.")
            raise OSError(error, os.strerror(error), f"{old} → {new}")
        # Cross-parent rename changes two directory entries on the same device.
        for fd in parents.values():
            os.fsync(fd)


def _snapshots(source, directory):
    repo = Repository(Config(source, directory))
    plain_file(directory / "repository.json")
    return tuple(item["id"] for item in repo.snapshots())


def _legacy_alias(registry, entry, key, old, destination):
    text = file_text(registry.legacy, optional=True)
    if text is None:
        return None
    # An unreadable/ambiguous legacy file might still point at the moving data.
    try:
        config = load_config(registry.legacy, check_source=False)
    except (AppError, OSError) as exc:
        raise AppError(f"Cannot check legacy settings for a storage alias at {registry.legacy}: {exc}") from exc
    matches = old is not None and getattr(config, key) == old and config.source_dir == entry.source
    for field in PATH_KEYS:
        path = getattr(config, field)
        if path is None:
            continue
        if (not disjoint(destination, path)
                or (old is not None and not disjoint(old, path) and not (field == key and matches))):
            raise AppError(f"Ambiguous storage overlap in legacy settings {registry.legacy}: {path}. "
                           "Review its source and saved paths before relocating storage.")
    return text if matches else None


def _build_plan(registry, move):
    """Capture the exact reviewed settings, location, and snapshot identities."""
    check_paths(registry.root, move.new, changing_settings=True)
    entries = registry.entries()
    entry = registry.select_ids([move.identity], entries)[0]
    check_paths(registry.root, *entry.paths, identity=entry.id)
    config = registry.load(entry, check_source=False)
    current = getattr(config, move.key)
    if current != move.old:
        raise AppError("The storage path changed since review. Preview and confirm the move again.")
    if move.old == move.new:
        return None
    if not disjoint(move.new, registry.root):
        raise AppError(f"Destination must be separate from application settings: {move.new}")
    candidate = replace(entry, **{"repository" if move.key == "repository_dir" else "restore": move.new})
    registry._check_isolation(candidate, [other for other in entries if other.id != move.identity])
    if move.old is not None and not disjoint(move.old, move.new):
        raise AppError("Old and new storage must be separate directories.")
    if _path_stat(move.new) is not None:
        raise AppError(f"Destination already exists: {move.new}. Choose a new directory.")
    alias = _legacy_alias(registry, entry, move.key, move.old, move.new)
    new_parent = _writable_directory(move.new.parent)
    parents = (_inode(new_parent),)
    original = _path_stat(move.old)
    if move.key == "repository_dir" and original is None:
        raise AppError(f"Backup repository is missing or unavailable: {move.old}. Reconnect it before moving.")
    if original is not None:
        if not stat.S_ISDIR(original.st_mode) or os.path.ismount(move.old):
            raise AppError(f"Storage must be a directory below its filesystem mount: {move.old}")
        old_parent = _writable_directory(move.old.parent)
        _writable_entry(move.old, old_parent)
        parents = (_inode(old_parent), *parents)
        if len({original.st_dev, old_parent.st_dev, new_parent.st_dev}) != 1:
            raise AppError("Storage must stay on the same filesystem. Choose a destination on the same device.")
        _supported_rename()
    snapshots = _snapshots(entry.source, move.old) if move.key == "repository_dir" else ()
    catalog_text = file_text(registry.catalog)
    _, row = _row(_object(catalog_text), move.identity)
    filename = registry.config_path(move.identity)
    plan = Plan(row, file_text(filename), alias, _inode(original) if original is not None else None, parents, snapshots)
    # Verify the exact captured data can be interpreted by a fresh process.
    Plan.read(json.loads(json_text(asdict(plan))), move, registry)
    for path in (registry.catalog, filename, registry.root / PENDING, registry.root / HISTORY,
                 *((registry.legacy,) if alias is not None else ())):
        _writable_entry(path, _writable_directory(path.parent))
    journal_size = len(json_text(asdict(plan)).encode("utf-8"))
    history_text = file_text(registry.root / HISTORY, optional=True) or ""
    required = len(catalog_text.encode("utf-8")) + len(history_text.encode("utf-8")) + 3 * journal_size + 65536
    for directory in {registry.root, filename.parent}:
        if shutil.disk_usage(directory).free < required:
            raise AppError(f"Insufficient free space for the relocation journal and settings in {directory}.")
    return plan


def review_move(registry, identity, key, destination, *, recover=True, notify=recovery_notice):
    """Build a preview while paths are stable, then release locks for input."""
    with operation(registry, recover=recover, notify=notify), registry.write_lock():
        check_paths(registry.root, identity=identity, changing_settings=True)
        current = registry.find(identity)
        value = user_path(destination).absolute()
        no_symlinks(value)
        new = canonical_path(str(value.resolve()))
        old = getattr(current, "repository" if key == "repository_dir" else "restore")
        move = Relocation(uuid4().hex, identity, key, old, new)
        return current, move, _build_plan(registry, move)


def show_plan(registry, entry, move, plan):
    print(f"Storage change for {entry.name} [{entry.id}]\nSource stays at {entry.source}")
    print(f"{LABELS[move.key]}\n  Current: {move.old or 'Not configured'}\n  Proposed: {move.new}")
    if plan is None:
        print("The storage path is already configured. No change is needed.")
        return
    if plan.inode is None:
        print("This restore folder has no directory to move. Only settings will change.")
    print(f"Settings to update: {registry.catalog} and {registry.config_path(entry.id)}")
    print(f"Legacy alias to update: {registry.legacy}" if plan.alias is not None else "Legacy alias to update: none")
    print("Use a complete directory for this profile. Bring all commands and scheduled jobs that share this "
          "application state up to date before moving, and close any older sessions.")
    print("Update any separate config copies and log paths that use the old location.")


def suggested_folder(entry, key):
    parent = Path.home() / ("Backups" if key == "repository_dir" else "Recovered") / "LinuxBackup"
    return parent / f"{storage_prefix(entry.name)}-{entry.id}"


def _settings_state(registry, move, plan):
    """Accept only the recorded before/after settings, even after partial writes."""
    catalog = _object(file_text(registry.catalog))
    index, entry = _row(catalog, move.identity)
    new_entry = {**plan.row, move.key: str(move.new)}
    if entry not in (plan.row, new_entry):
        raise AppError(f"Catalog entry for [{move.identity}] was edited during relocation.")
    files = []
    for path, before in ((registry.config_path(move.identity), plan.config), (registry.legacy, plan.alias)):
        if before is not None:
            after = json_text({**_object(before), move.key: str(move.new)})
            current = file_text(path)
            if current not in (before, after):
                raise AppError(f"Settings were edited during relocation: {path}")
            files.append((path, current, before, after))
    history = relocation_history(registry.root)
    if any(item.txn == move.txn and item != move for item in history):
        raise AppError("Relocation history disagrees with the pending transaction.")
    return catalog, index, new_entry, files, history


def _publish_settings(registry, move, plan, *, forward):
    catalog, index, new_entry, files, history = _settings_state(registry, move, plan)
    for path, current, before, after in files:
        expected = after if forward else before
        if current != expected:
            durable_text(path, expected)
    expected = new_entry if forward else plan.row
    if catalog["profiles"][index] != expected:
        catalog["profiles"][index] = expected
        durable_text(registry.catalog, json_text(catalog))
    next_history = [entry for entry in history if entry.txn != move.txn]
    if forward:
        next_history.append(move)
    if next_history != history:
        durable_text(registry.root / HISTORY, json_text({"version": 1, "moves": [item.record() for item in next_history]}))


def _verify_data(move, plan, *, forward):
    target = move.new if forward else move.old
    if plan.inode is None:
        if forward and (_path_stat(move.new) is not None or _path_stat(move.old) is not None):
            raise AppError("A restore directory appeared during the settings-only change. Review its paths again.")
        return
    if _directory_identity(target) != plan.inode:
        raise AppError(f"Cannot find the recorded storage directory at {target}.")
    if move.key == "repository_dir" and _snapshots(Path(plan.row["source_dir"]), target) != plan.snapshots:
        raise AppError(f"Recorded snapshot manifests differ at {target}.")


def _verify_settings(registry, move, plan, *, forward):
    catalog, index, new_entry, files, history = _settings_state(registry, move, plan)
    if (catalog["profiles"][index] != (new_entry if forward else plan.row)
            or any(current != (after if forward else before) for _, current, before, after in files)
            or (move in history) != forward):
        raise AppError("Could not verify agreement between the catalog, saved settings, and relocation history.")
    registry.load(registry.find(move.identity), check_source=False)


def _recover(registry, raw, move):
    """Roll back prepared work, or verify and finish a committed change."""
    plan = Plan.read(raw.get("plan"), move, registry)
    _settings_state(registry, move, plan)
    entries = registry.entries()
    entry = registry.select_ids([move.identity], entries)[0]
    others = [other for other in entries if other.id != move.identity]
    field = "repository" if move.key == "repository_dir" else "restore"
    for path in (move.old, move.new):
        registry._check_isolation(replace(entry, **{field: path}), others)
    forward = raw["phase"] == "committed"
    if not forward and plan.inode is not None:
        old_inode = _directory_identity(move.old)
        new_inode = _directory_identity(move.new)
        if old_inode == plan.inode and new_inode == plan.inode:
            raise AppError("The recorded storage directory appears at both paths.")
        if new_inode == plan.inode:
            if _path_stat(move.old) is not None:
                raise AppError(f"Cannot roll back because the old location is occupied: {move.old}")
            _verify_data(move, plan, forward=True)
            _rename_directory(move.new, move.old, plan.inode, plan.parents[::-1])
    _verify_data(move, plan, forward=forward)
    if not forward:
        _publish_settings(registry, move, plan, forward=False)
    _verify_settings(registry, move, plan, forward=forward)
    # An earlier process may have stopped just after a rename/replace and
    # before syncing its parent. Sync verified entries again before clearing.
    directories = {registry.root, registry.config_path(move.identity).parent}
    if plan.inode is not None:
        directories.update((move.old.parent, move.new.parent))
    for directory in directories:
        sync_directory(directory)
    durable_remove(registry.root / PENDING)


def _recover_pending(registry, notify):
    """Run only under the outer exclusive lock and catalog write lock."""
    pending = pending_record(registry.root)
    if pending is not None:
        raw, move = pending
        try:
            _recover(registry, raw, move)
        except (AppError, OSError) as exc:
            raise AppError(f"{move.recovery_message()} Recovery stopped: {exc}") from exc
        state = "completed" if raw["phase"] == "committed" else "rolled back"
        notify(f"Recovered storage relocation for [{move.identity}]: {state}.")


@contextmanager
def operation(registry, *, recover=True, notify=recovery_notice):
    """Protect path loading through the last use, with no lock upgrade."""
    with operation_lock(registry.root):
        relocation_history(registry.root)
        if pending_record(registry.root) is None or not recover:
            yield
            return
    try:
        with operation_lock(registry.root, exclusive=True), registry.write_lock():
            _recover_pending(registry, notify)
    except (AppError, OSError) as exc:
        notify(f"Recovery pending: {exc}")
    with operation_lock(registry.root):
        # A malformed guard is unsafe for all operations. A validated pending
        # path still permits unrelated configs without consulting the catalog.
        relocation_history(registry.root)
        pending_record(registry.root)
        yield


def execute_move(registry, move, reviewed, *, announce=print, notify=recovery_notice):
    """Write intent first and leave it in place across interruptions."""
    with operation_lock(registry.root, exclusive=True), registry.write_lock():
        _recover_pending(registry, notify)
        # A symlink introduced anywhere in the reviewed destination is unsafe.
        no_symlinks(move.new)
        current = _build_plan(registry, move)
        if current != reviewed:
            raise AppError("Storage, snapshots, or settings changed since review. Preview and confirm the move again.")
        if current is None:
            return
        journal = registry.root / PENDING
        raw = {"version": 1, "phase": "prepared", "move": move.record(), "plan": asdict(current)}
        try:
            durable_text(journal, json_text(raw))
            if current.inode is not None:
                _rename_directory(move.old, move.new, current.inode, current.parents)
            _verify_data(move, current, forward=True)
            _publish_settings(registry, move, current, forward=True)
            _verify_settings(registry, move, current, forward=True)
            _verify_data(move, current, forward=True)
            # Before this durable commit point, recovery always rolls back.
            durable_text(journal, json_text({**raw, "phase": "committed"}))
            durable_remove(journal)
        except (AppError, OSError) as exc:
            pending = pending_record(registry.root)
            if pending is not None and pending[0]["phase"] == "prepared":
                try:
                    _recover(registry, *pending)
                except (AppError, OSError) as rollback:
                    raise AppError(f"Move failed: {exc}. {move.recovery_message()} Recovery stopped: {rollback}") from exc
                raise AppError(f"Move failed and was rolled back: {exc}") from exc
            detail = f" {move.recovery_message()}" if pending is not None else " Check status before retrying."
            raise AppError(f"Move did not finish cleanly: {exc}.{detail}") from exc
    result = "No files were moved." if reviewed.inode is None else "Storage directory moved."
    announce(f"{result} [{move.identity}]\n  From: {move.old or 'Not configured'}\n  To: {move.new}")
    announce(f"Inspect status and snapshots with --profile {move.identity}, then restore a sample file.")

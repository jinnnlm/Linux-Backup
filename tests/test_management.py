"""Exercise real Linux relocation, crash recovery, and CLI process contention."""
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from dataclasses import replace
import errno
import io
import json
import os
from pathlib import Path
import select
import shutil
import stat
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from integrity_backup import management, service
from integrity_backup.cli import main
from integrity_backup.config import load_config
from integrity_backup.coordination import HISTORY, PENDING
from integrity_backup.manifests import atomic_json
from integrity_backup.profiles import ProfileRegistry, new_id, settings
from integrity_backup.repository import Repository
from tests.helpers import TemporarySource

PROJECT = Path(__file__).resolve().parents[1]
ENTRY = PROJECT / "file_audit_backup.py"
RSYNC = shutil.which("rsync")

# Stop a real process between durable steps instead of relying on exception
# unwinding. The child is always pointed at this test's private XDG state.
FAULT_CHILD = r"""
import json, os, sys, time
from pathlib import Path
from integrity_backup import management
from integrity_backup.cli import main

stage, point, mode, *args = sys.argv[1:]

def trip(target, position):
    if (target, position) != (stage, point):
        return
    if mode == "fail":
        raise OSError("injected write failure")
    if mode == "pause":
        print("relocation paused", flush=True)
        if sys.stdin.readline() != "continue\n":
            os._exit(91)
        return
    os._exit(91)

def instrument(name, label):
    original = getattr(management, name)
    def wrapped(*args, **kwargs):
        target = label(*args)
        trip(target, "before")
        result = original(*args, **kwargs)
        trip(target, "after")
        return result
    setattr(management, name, wrapped)

def text_stage(path, content):
    if path.name == "relocation-pending.json":
        return json.loads(content)["phase"]
    return {"profiles.json": "catalog", "config.json": "alias",
            "relocations.json": "history"}.get(path.name, "config")

instrument("_rename_directory", lambda *args: "rename")
instrument("durable_text", text_stage)
instrument("durable_remove", lambda *args: "clear")
raise SystemExit(main(args))
"""


@unittest.skipUnless(sys.platform.startswith("linux"), "Storage relocation needs Linux")
class ManagementTests(TemporarySource):
    def setUp(self):
        super().setUp()
        self.registry = ProfileRegistry()
        self.write("approved.txt")
        self.entry = self.registry.add(new_id(), "Mondragon", self.config)
        source = self.root / "other-source"
        source.mkdir()
        (source / "other.txt").write_text("other\n")
        self.other_config = replace(self.config, source_dir=source, repository_dir=self.root / "other-repo",
                                    restore_dir=self.root / "other-restore", overdue_hours=12)
        self.other = self.registry.add(new_id(), "Durban", self.other_config)
        self.destination = self.root / "new parent" / f"Mondragon-{self.entry.id}"
        self.destination.parent.mkdir()
        self.cwd = self.root / "outside the checkout"
        self.cwd.mkdir()
        self.pending = self.registry.root / PENDING
        self.history = self.registry.root / HISTORY

    def invoke(self, *args, inputs="", executable=None, timeout=25):
        command = executable or [sys.executable, str(ENTRY)]
        return subprocess.run([*command, *map(str, args)], cwd=self.cwd, input=inputs,
                              text=True, capture_output=True, timeout=timeout)

    def call(self, *args, answers=None):
        """Run without inheriting the test runner's terminal."""
        stdin = io.StringIO()
        input_effect = AssertionError("Noninteractive CLI test unexpectedly called input()") if answers is None else answers
        with (
            patch.object(sys, "stdin", stdin),
            patch.object(stdin, "isatty", return_value=answers is not None),
            patch("builtins.input", side_effect=input_effect),
            redirect_stdout(io.StringIO()) as out,
            redirect_stderr(io.StringIO()) as err,
        ):
            code = main(list(map(str, args)))
        return code, out.getvalue(), err.getvalue()

    @contextmanager
    def running(self, process):
        with process:
            try:
                yield process
            finally:
                if process.poll() is None:
                    process.kill()

    def move_args(self, directory=None, *, key="--backup-dir", flag="--yes"):
        args = ("profiles", "move-storage", self.entry.id, key, str(directory or self.destination))
        return (*args, flag) if flag else args

    def initialize(self, *, legacy=False):
        service.create_baseline(self.config)
        if legacy:
            atomic_json(self.registry.legacy, {**settings(self.config), "overdue_hours": 17, "extra": ["keep"]})

    def assert_location(self, folder, *, key="repository_dir"):
        entry = self.registry.find(self.entry.id)
        self.assertEqual(getattr(self.registry.load(entry), key), folder)
        self.assertEqual(json.loads(self.registry.config_path(entry.id).read_text())[key], str(folder))
        catalog = json.loads(self.registry.catalog.read_text())
        self.assertEqual(next(row[key] for row in catalog["profiles"] if row["id"] == entry.id), str(folder))

    def instrument(self, stage, point, mode, *args, as_process=False):
        environment = dict(os.environ, PYTHONPATH=str(PROJECT))
        command = [sys.executable, "-u", "-c", FAULT_CHILD, stage, point, mode, *map(str, args)]
        options = dict(cwd=self.cwd, env=environment, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if as_process:
            return subprocess.Popen(command, stdin=subprocess.PIPE, **options)
        return subprocess.run(command, input="", timeout=25, **options)

    def wait_output(self, process, needle):
        # Use the raw descriptor so Python's text pipe buffering cannot hide a
        # line from select(). Children are launched with unbuffered output.
        output = b""
        while needle.encode() not in output and select.select([process.stdout], [], [], 10)[0]:
            block = os.read(process.stdout.fileno(), 65536)
            if not block:
                break
            output += block
        self.assertIn(needle.encode(), output)

    def test_rename_preserves_raw_settings_and_works_from_offline_selector(self):
        self.initialize()
        repo = Repository(self.config)
        repo.record_attempt("failed", error="test attempt")
        previous = {p: p.read_bytes() for p in (repo.baseline_path, self.registry.config_path(self.entry.id),
                                               self.registry.config_path(self.other.id))}
        catalog = json.loads(self.registry.catalog.read_text())
        catalog["extra"] = 4
        for row in catalog["profiles"]:
            row["extra"] = row["id"]
        atomic_json(self.registry.catalog, catalog)
        result = self.invoke("profiles", "rename", self.entry.id, "  Thesis  ")
        self.assertEqual(result.returncode, 0, result.stderr)
        for name in ("", "DＵＲＢＡＮ", "bad\x1bname"):
            self.assertEqual(self.call("profiles", "rename", self.entry.id, name)[0], 1)
        self.assertEqual(self.call("profiles", "rename", self.entry.id, "THESIS")[0], 0)
        self.config.source_dir.rename(self.root / "offline")
        result = self.invoke("menu", inputs="m\n2\n1\nCancelled\nno\n1\nNew Thesis\nyes\n4\nq\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Rename cancelled", result.stdout)
        self.assertIn(f"New Thesis [{self.entry.id}]", result.stdout)
        actual = json.loads(self.registry.catalog.read_text())
        for row in catalog["profiles"]:
            if row["id"] == self.entry.id:
                row["name"] = "New Thesis"
        self.assertEqual(actual, catalog)
        self.assertEqual({p: p.read_bytes() for p in previous}, previous)
        self.assertEqual(repo.latest_attempt()["error"], "test attempt")

    def test_menu_move_review_cancels_and_explicit_menu_requires_registration(self):
        self.initialize()
        result = self.invoke("--profile", self.entry.id, "menu",
                             inputs=f"10\n2\n{self.destination}\nno\n4\n7\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Storage change cancelled", result.stdout)
        self.assertFalse(self.destination.exists())
        self.assertFalse(self.pending.exists())
        self.assert_location(self.config.repository_dir)
        config = self.config_file()
        result = self.invoke("--config", config, "menu", inputs="10\n7\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("requires a registered Backup Profile", result.stdout)

    @unittest.skipUnless(RSYNC, "snapshot relocation test needs real rsync")
    def test_repository_relocation_preserves_snapshot_links_and_other_profile(self):
        self.initialize(legacy=True)
        before = Repository(self.config).baseline_path.read_bytes()
        first = service.backup(self.config)["id"]
        self.write("new.txt", b"added\n")
        second = service.backup(self.config)["id"]
        other = service.backup(self.other_config)["id"]
        other_metadata = {p: p.read_bytes() for p in self.other_config.repository_dir.rglob("*.json")}
        files = [Path("snapshots") / identity / "data/approved.txt" for identity in (first, second)]
        inode = (self.config.repository_dir / files[0]).stat().st_ino
        self.assertEqual((self.config.repository_dir / files[1]).stat().st_ino, inode)
        stale = self.root / "manual config.json"
        shutil.copyfile(self.registry.config_path(self.entry.id), stale)
        config_path = self.registry.config_path(self.entry.id)
        atomic_json(config_path, {**settings(self.config), "custom_threshold_label": "kept"})
        result = self.invoke(*self.move_args(flag="--dry-run"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(str(self.registry.legacy), result.stdout)
        self.assertFalse(self.pending.exists())
        self.assertTrue(self.config.repository_dir.is_dir())
        result = self.invoke(*self.move_args())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_location(self.destination)
        self.assertFalse(self.config.repository_dir.exists())
        self.assertEqual((self.destination / "baseline.json").read_bytes(), before)
        for path in files:
            copy = self.destination / path
            self.assertEqual(copy.read_bytes(), b"approved\n")
            self.assertEqual(stat.S_IMODE(copy.stat().st_mode), 0o640)
            self.assertEqual(copy.stat().st_ino, inode)
        self.assertEqual(json.loads(config_path.read_text())["custom_threshold_label"], "kept")
        self.assertEqual(load_config(config_path).overdue_hours, self.config.overdue_hours)
        self.assertEqual(load_config(self.registry.legacy).overdue_hours, 17)
        self.assertEqual(json.loads(self.registry.legacy.read_text())["extra"], ["keep"])
        for selector in ((), ("--profile", self.entry.id), ("--config", config_path)):
            result = self.invoke(*selector, "snapshots")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(all(identity in result.stdout for identity in (first, second)))
        result = self.invoke("--profile", self.entry.id, "restore", first, "approved.txt",
                             "--output-dir", self.config.restore_dir)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.config.restore_dir / "approved.txt").read_bytes(), b"approved\n")
        self.assertEqual(self.registry.load(self.registry.find(self.other.id)), self.other_config)
        self.assertEqual({p: p.read_bytes() for p in other_metadata}, other_metadata)
        self.assertEqual(Repository(self.other_config).snapshots()[0]["id"], other)
        latest = self.destination.with_name("third-location")
        self.assertEqual(self.invoke(*self.move_args(latest)).returncode, 0)
        saved = self.registry.catalog.read_bytes()
        self.registry.catalog.write_text("broken")
        result = self.invoke("--config", stale, "backup")
        self.assertEqual(result.returncode, 1)
        self.assertIn(str(latest), result.stderr)
        self.assertIn(self.entry.id, result.stderr)
        self.assertFalse(self.config.repository_dir.exists())
        unrelated = self.root / "unrelated.json"
        atomic_json(unrelated, settings(self.other_config))
        self.assertEqual(self.invoke("--config", unrelated, "status").returncode, 0)
        self.registry.catalog.write_bytes(saved)

    def test_restore_moves_copies_and_then_supports_settings_only(self):
        self.config.restore_dir.mkdir()
        copy = self.config.restore_dir / "a copy"
        copy.write_text("untouched")
        inode = copy.stat().st_ino
        self.assertEqual(self.invoke(*self.move_args(key="--restore-dir")).returncode, 0)
        self.assert_location(self.destination, key="restore_dir")
        self.assertEqual((self.destination / copy.name).stat().st_ino, inode)
        self.assertEqual((self.destination / copy.name).read_text(), "untouched")
        third_source = self.root / "third source"
        third_source.mkdir()
        absent = self.root / "absent"
        config = replace(self.config, source_dir=third_source, repository_dir=self.root / "third repo", restore_dir=absent)
        entry = self.registry.add(new_id(), "Third", config)
        args = ("profiles", "move-storage", entry.id, "--restore-dir", self.root / "future", "--yes")
        result = self.instrument("catalog", "after", "crash", *args)
        self.assertEqual(result.returncode, 91, result.stderr)
        result = self.invoke("--profile", entry.id, "status")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("rolled back", result.stderr)
        self.assertEqual(self.registry.find(entry.id).restore, absent)
        result = self.invoke(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Only settings will change", result.stdout)
        self.assertIn("No files were moved", result.stdout)
        self.assertFalse((self.root / "future").exists())
        self.assertFalse(absent.exists())
        self.assertEqual(self.registry.find(entry.id).restore, self.root / "future")

    def test_validation_and_stale_review(self):
        self.assertIn("missing or unavailable", self.call(*self.move_args())[2])
        self.initialize()
        repository = self.config.repository_dir
        repository_files = set(repository.iterdir())
        tracked = {self.registry.catalog, self.registry.config_path(self.entry.id), *repository_files}
        before = {path: path.read_bytes() for path in tracked}

        args = self.move_args(flag=None)
        code, out, err = self.call(*args)
        self.assertEqual(code, 1, err)
        self.assertEqual(out, "")
        self.assertIn("Noninteractive storage moves require --yes to apply or --dry-run to preview", err)
        result = self.invoke(*args, timeout=5)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, err)

        self.assertEqual(set(repository.iterdir()), repository_files)
        self.assertEqual({path: path.read_bytes() for path in tracked}, before)
        self.assertFalse(self.destination.exists())
        self.assertFalse(self.pending.exists())
        self.assertFalse(self.history.exists())
        self.assertEqual(self.invoke(*self.move_args(flag=None), "--restore-dir", self.destination).returncode, 2)
        self.assertEqual(self.invoke(*self.move_args(), "--dry-run").returncode, 2)
        self.assertEqual(self.invoke("--profile", self.entry.id, *self.move_args()).returncode, 2)
        self.assertEqual(self.call(*self.move_args(self.config.repository_dir))[0], 0)
        link = self.root / "dangling"
        link.symlink_to(self.root / "missing")
        directory = self.root / "empty"
        directory.mkdir()
        file = self.root / "occupied"
        file.write_text("keep")
        for path in (link, link / "leaf", directory, file, self.config.source_dir / "leaf",
                     self.other_config.restore_dir / "leaf", self.registry.root / "leaf",
                     self.root / "missing-parent" / "leaf", self.config.repository_dir / "leaf", Path("/")):
            with self.subTest(path=path):
                self.assertEqual(self.call(*self.move_args(path))[0], 1)
        atomic_json(self.config.repository_dir / "repository.json", {"version": 1, "source": str(self.root)})
        self.assertIn("different source", self.call(*self.move_args())[2])
        atomic_json(self.config.repository_dir / "repository.json", {"version": 1, "source": str(self.config.source_dir)})
        if os.geteuid() != 0:
            self.destination.parent.chmod(0o500)
            try:
                self.assertIn("writable and searchable", self.call(*self.move_args())[2])
            finally:
                self.destination.parent.chmod(0o700)
        other_filesystem = Path("/dev/shm")
        if other_filesystem.is_dir() and self.root.stat().st_dev != other_filesystem.stat().st_dev:
            self.assertIn("same filesystem", self.call(*self.move_args(other_filesystem / new_id()))[2])
        _, move, plan = management.review_move(self.registry, self.entry.id, "repository_dir", self.destination)
        atomic_json(self.registry.config_path(self.entry.id), {**settings(self.config), "overdue_hours": 13})
        with self.assertRaisesRegex(management.AppError, "changed since review"):
            management.execute_move(self.registry, move, plan)
        self.assertFalse(self.pending.exists())

    def test_interactive_move_requires_reviewed_confirmation(self):
        self.initialize()
        repository = self.config.repository_dir
        original = repository.stat().st_ino
        args = self.move_args(flag=None)

        code, out, err = self.call(*args, answers=("no",))
        self.assertEqual((code, err), (0, ""))
        self.assertIn(f"Proposed: {self.destination}", out)
        self.assertIn("Storage change cancelled.", out)
        self.assert_location(repository)
        self.assertFalse(self.destination.exists())
        self.assertFalse(self.pending.exists())

        code, out, err = self.call(*args, answers=("yes",))
        self.assertEqual((code, err), (0, ""))
        self.assertIn(f"Proposed: {self.destination}", out)
        self.assertIn("Storage directory moved.", out)
        self.assert_location(self.destination)
        self.assertEqual(self.destination.stat().st_ino, original)
        self.assertFalse(repository.exists())

    def test_legacy_unrelated_untouched_and_ambiguous_alias_refused(self):
        self.initialize()
        atomic_json(self.registry.legacy, settings(replace(self.other_config, repository_dir=self.config.repository_dir)))
        self.assertIn("Ambiguous storage overlap", self.call(*self.move_args())[2])
        atomic_json(self.registry.legacy, settings(self.other_config))
        data = self.registry.legacy.read_bytes()
        result = self.invoke(*self.move_args())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.registry.legacy.read_bytes(), data)

    def test_destination_race_preserves_both_directories(self):
        self.initialize()
        real = management._rename_directory
        def race(old, new, inode, parents):
            new.mkdir()
            real(old, new, inode, parents)
        with patch.object(management, "_rename_directory", side_effect=race):
            code, _, err = self.call(*self.move_args())
        self.assertEqual(code, 1)
        self.assertIn("Destination already exists", err)
        self.assertEqual(list(self.destination.iterdir()), [])
        self.assert_location(self.config.repository_dir)
        self.assertTrue((self.config.repository_dir / "baseline.json").is_file())
        self.assertFalse(self.pending.exists())

    def test_recoverable_error_rolls_back_all_settings(self):
        self.initialize(legacy=True)
        inode = self.config.repository_dir.stat().st_ino
        result = self.instrument("history", "before", "fail", *self.move_args())
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("rolled back", result.stderr)
        self.assert_location(self.config.repository_dir)
        self.assertEqual(self.config.repository_dir.stat().st_ino, inode)
        self.assertFalse(self.destination.exists())
        self.assertFalse(self.pending.exists())
        self.assertEqual(load_config(self.registry.legacy).repository_dir, self.config.repository_dir)

    def test_fresh_process_recovers_every_publication_step(self):
        self.initialize(legacy=True)
        original = self.config.repository_dir
        inode = original.stat().st_ino
        for stage in ("prepared", "rename", "config", "alias", "catalog", "history", "committed", "clear"):
            for point in ("before", "after"):
                with self.subTest(stage=stage, point=point):
                    result = self.instrument(stage, point, "crash", *self.move_args())
                    self.assertEqual(result.returncode, 91, result.stderr)
                    committed = stage == "clear" or (stage == "committed" and point == "after")
                    result = self.invoke("--profile", self.entry.id, "status")
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertFalse(self.pending.exists())
                    folder = self.destination if committed else original
                    self.assert_location(folder)
                    self.assertEqual(folder.stat().st_ino, inode)
                    self.assertEqual(load_config(self.registry.legacy).repository_dir, folder)
                    if committed:
                        # Use the next never-used destination. Retired storage
                        # is deliberately unavailable even to the same profile.
                        original = self.destination
                        self.destination = self.destination.with_name(new_id())

    def test_interrupted_recovery_and_ambiguous_disk_state(self):
        self.initialize(legacy=True)
        result = self.instrument("catalog", "after", "crash", *self.move_args())
        self.assertEqual(result.returncode, 91, result.stderr)
        self.assertTrue(self.pending.is_file())
        result = self.invoke(*self.move_args(flag="--dry-run"))
        self.assertEqual(result.returncode, 1)
        self.assertTrue(self.destination.is_dir())
        self.assertTrue(self.pending.is_file())
        old = self.config.repository_dir
        old.mkdir()
        (old / "unexpected").write_text("keep")
        broken = self.invoke("--profile", self.entry.id, "backup")
        self.assertEqual(broken.returncode, 1)
        for phrase in (str(old), str(self.destination), "occupied", "journal"):
            self.assertIn(phrase, broken.stderr)
        self.assertTrue(self.pending.exists())
        self.assertEqual((old / "unexpected").read_text(), "keep")
        self.assertTrue((self.destination / "baseline.json").exists())
        self.assertEqual(self.call("profiles", "rename", self.entry.id, "Still blocked")[0], 1)
        with self.assertRaisesRegex(management.AppError, "Pending storage relocation"):
            source = self.root / "pending-test source"
            source.mkdir()
            self.registry.add(new_id(), "Pending add", replace(self.config, source_dir=source,
                                                               repository_dir=old,
                                                               restore_dir=self.root / "pending-test restore"))
        unrelated = self.root / "unrelated.json"
        atomic_json(unrelated, settings(self.other_config))
        self.assertEqual(self.invoke("--config", unrelated, "status").returncode, 0)
        old.rename(self.root / "preserved unexpected data")
        result = self.instrument("rename", "after", "crash", "--profile", self.entry.id, "status")
        self.assertEqual(result.returncode, 91, result.stderr)
        self.assertTrue(old.is_dir())
        self.assertTrue(self.pending.exists())
        result = self.invoke("--profile", self.entry.id, "status")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("rolled back", result.stderr)
        self.assert_location(old)
        self.assertFalse(self.pending.exists())

    @unittest.skipUnless(RSYNC, "contention test needs real rsync")
    def test_backup_and_relocation_contend_and_idle_menu_refreshes(self):
        self.initialize(legacy=True)
        tools = self.root / "fixture tools"
        tools.mkdir()
        wrapper = tools / "rsync"
        # Block real rsync on a FIFO before copying. stdin remains the app's
        # list of files, which real rsync receives after the FIFO is released.
        marker = self.root / "backup entered"
        release = self.root / "release backup"
        os.mkfifo(release)
        wrapper.write_text("#!/bin/sh\n: > \"$TEST_MARKER\"\nread -r answer < \"$TEST_RELEASE\"\n"
                           "exec \"$TEST_REAL_RSYNC\" \"$@\"\n")
        wrapper.chmod(0o700)
        environment = dict(os.environ, PATH=f"{tools}:{os.environ['PATH']}", TEST_REAL_RSYNC=RSYNC,
                           TEST_MARKER=str(marker), TEST_RELEASE=str(release))
        command = [sys.executable, "-u", str(ENTRY)]
        with self.running(subprocess.Popen([*command, "--profile", self.entry.id, "menu"], cwd=self.cwd, text=True,
                                           stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)) as menu:
            self.wait_output(menu, "Choose an option")
            with self.running(subprocess.Popen([*command, "--profile", self.entry.id, "backup"], cwd=self.cwd,
                                               env=environment, stdout=subprocess.PIPE,
                                               stderr=subprocess.PIPE, text=True)) as backup:
                try:
                    # Opening the write end nonblocking succeeds only once the
                    # real backup child has entered its gated copy operation.
                    deadline = time.monotonic() + 10
                    while True:
                        try:
                            fd = os.open(release, os.O_WRONLY | os.O_NONBLOCK)
                            break
                        except OSError as exc:
                            if exc.errno != errno.ENXIO or time.monotonic() >= deadline:
                                raise
                            time.sleep(0.02)
                    try:
                        self.assertTrue(marker.exists())
                        result = self.invoke(*self.move_args())
                        self.assertEqual(result.returncode, 3, result.stderr)
                    finally:
                        os.write(fd, b"go\n")
                        os.close(fd)
                    _, err = backup.communicate(timeout=20)
                    self.assertEqual(backup.returncode, 0, err)
                finally:
                    if backup.poll() is None:
                        backup.kill()
            self.assertEqual(self.invoke("profiles", "rename", self.entry.id, "Updated").returncode, 0)
            with self.running(self.instrument("rename", "after", "pause", *self.move_args(), as_process=True)) as move:
                try:
                    self.wait_output(move, "relocation paused")
                    installed = os.environ.get("CIT244_TEST_INSTALLED")
                    result = self.invoke("--profile", self.entry.id, "backup",
                                         executable=[installed] if installed else None)
                    self.assertEqual(result.returncode, 3, result.stderr)
                    result = self.invoke("backup")
                    self.assertEqual(result.returncode, 3, result.stderr)
                    self.assertFalse(self.config.repository_dir.exists())
                    _, err = move.communicate("continue\n", timeout=20)
                    self.assertEqual(move.returncode, 0, err)
                finally:
                    if move.poll() is None:
                        move.kill()
            out, err = menu.communicate("8\n3\n7\n", timeout=20)
            self.assertEqual(menu.returncode, 0, err)
            self.assertIn(f"Updated [{self.entry.id}]", out)
            self.assertIn(str(self.destination), out)
            self.assertIn("Verified backup published", out)
        self.assertFalse(self.config.repository_dir.exists())
        repo = Repository(replace(self.config, repository_dir=self.destination))
        self.assertEqual(len(repo.snapshots()), 2)
        log = self.root / "scheduled.log"
        scheduled = [installed] if installed else [sys.executable, str(ENTRY)]
        with log.open("w") as stream:
            result = subprocess.run([*scheduled, "--profile", self.entry.id, "backup"], cwd=self.cwd,
                                    env={"XDG_CONFIG_HOME": os.environ["XDG_CONFIG_HOME"],
                                         "HOME": str(Path.home()), "PATH": "/usr/bin:/bin"},
                                    stdin=subprocess.DEVNULL, stdout=stream,
                                    stderr=subprocess.STDOUT, timeout=20)
        output = log.read_text()
        self.assertEqual(result.returncode, 0, output)
        self.assertIn(f"[{self.entry.id}]", output)
        snapshot = repo.snapshots()[0]["id"]
        self.assertIn(f"Verified backup published: {snapshot}", output)
        self.assertTrue((self.destination / "snapshots" / snapshot / "manifest.json").is_file())
        self.assertFalse(self.config.repository_dir.exists())

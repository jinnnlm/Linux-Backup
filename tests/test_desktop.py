"""Test the noninteractive desktop adapter against private Linux profiles."""
from contextlib import redirect_stderr
from dataclasses import replace
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

from integrity_backup import service
from integrity_backup.cli import main
from integrity_backup.desktop import EXPLICIT, DesktopSession
from integrity_backup.errors import AppError
from integrity_backup.profiles import new_id, settings
from integrity_backup.repository import Repository
from tests.helpers import TemporarySource

LINUX = sys.platform.startswith("linux")
RSYNC = LINUX and shutil.which("rsync")
PROJECT = Path(__file__).resolve().parents[1]


class DispatchTests(unittest.TestCase):
    def test_gui_dispatch_is_lazy_and_preserves_selectors(self):
        with patch("integrity_backup.cli.require_linux"), patch("integrity_backup.gui.launch.launch", return_value=0) as launch:
            for args, expected in (([], (None, None)), (["gui"], (None, None)),
                                   (["--profile", "id", "gui"], ("id", None)),
                                   (["--config", "my config.json", "gui"], (None, "my config.json"))):
                with self.subTest(args=args):
                    self.assertEqual(main(args), 0)
                    launch.assert_called_with(*expected)

    def test_gui_refuses_missing_qt_and_missing_display_without_prompting(self):
        for qt, reason in ((False, "requires PySide6"), (True, "No graphical display")):
            with self.subTest(qt=qt), patch.dict(os.environ, {}, clear=True), \
                    patch("integrity_backup.cli.require_linux"), \
                    patch("integrity_backup.gui.launch.find_spec", return_value=object() if qt else None), \
                    patch("builtins.input", side_effect=AssertionError("Unexpected terminal prompt")), \
                    redirect_stderr(io.StringIO()) as error:
                self.assertEqual(main(["gui"]), 1)
                self.assertIn(reason, error.getvalue())


@unittest.skipUnless(LINUX, "desktop storage operations require Linux")
class DesktopTests(TemporarySource):
    def setUp(self):
        super().setUp()
        self.gui = DesktopSession()
        self.write("notes.txt")
        prompt = patch("builtins.input", side_effect=AssertionError("Unexpected terminal prompt in desktop request"))
        prompt.start()
        self.addCleanup(prompt.stop)

    def register(self, name="Research", config=None):
        config = config or self.config
        entry, prepared = self.gui.preview_add(new_id(), name, settings(config))
        return self.gui.add(entry, prepared)

    def second(self):
        source = self.root / "second source"
        source.mkdir()
        (source / "other.txt").write_text("distinct contents\n")
        return replace(self.config, source_dir=source, repository_dir=self.root / "second repository",
                       restore_dir=self.root / "second recovery")

    def test_existing_and_explicit_config_metadata_is_independent_of_qt(self):
        self.assertEqual(self.gui.overview().profiles, ())
        entry = self.register()
        with patch("integrity_backup.service.scan", side_effect=AssertionError("Overview must not scan")):
            summary = self.gui.overview().profiles[0]
        self.assertEqual(summary.entry, entry)
        self.assertFalse(summary.recent)
        self.assertIn("No verified backup", summary.issues[0])
        self.gui.registry.catalog.write_text("broken catalog")
        explicit = self.config_file()
        save = explicit.read_bytes()
        isolated = DesktopSession(explicit)
        self.assertEqual(isolated.overview(first=True).profiles[0].entry.id, EXPLICIT)
        with self.assertRaisesRegex(AppError, "registered Backup Profiles"):
            isolated.rename(entry, "New")
        self.assertEqual(explicit.read_bytes(), save)

    def test_add_preview_and_baseline_separate_from_backup_with_stale_check(self):
        identity = new_id()
        with self.assertRaisesRegex(AppError, "disjoint"):
            self.gui.preview_add(identity, "Practice", {**settings(self.config), "restore_dir": str(self.source)})
        entry, config = self.gui.preview_add(identity, "Practice", settings(self.config))
        self.assertEqual(entry.id, identity)
        self.assertFalse(self.gui.registry.catalog.exists())
        self.assertFalse(self.config.repository_dir.exists())
        self.gui.add(entry, config)
        original = self.gui.review_baseline(identity)
        self.assertFalse(original.revision)
        self.gui.baseline(original)
        self.assertEqual(self.gui.snapshots(identity), ())
        with self.assertRaisesRegex(AppError, "changed since review"):
            self.gui.baseline(original)
        with self.assertRaisesRegex(AppError, "name already used"):
            self.register("ＰＲＡＣＴＩＣＥ", self.second())

    @unittest.skipUnless(RSYNC, "requires real rsync")
    def test_real_audit_partial_failure_report_and_matching_approved_restore(self):
        a = self.register()
        other = self.register("Notes", self.second())
        self.gui.baseline(self.gui.review_baseline(a.id))
        old = self.gui.backup(a.id)[1]
        source = self.source / "notes.txt"
        source.write_text("edited source\n")
        source.chmod(0o600)
        newer = self.gui.backup(a.id)[1]
        first, second = self.gui.audit((a.id, other.id, a.id))
        self.assertEqual(first.result["changed_paths"], 1)
        self.assertEqual(first.result["totals"]["content-modified"], 1)
        self.assertEqual(first.result["totals"]["permission-changed"], 1)
        self.assertGreaterEqual(first.finished, first.started)
        self.assertIsNone(second.result)
        self.assertIn("No trusted baseline", str(second.error))
        self.assertEqual(first.result["latest"]["id"], newer)
        self.assertEqual(first.result["changes"][0]["snapshot_id"], old)
        self.assertEqual(self.gui.files(a.id, old), ("notes.txt",))
        output = self.root / "audit.txt"
        self.gui.export((first, second), output)
        rendered = output.read_text()
        self.assertIn(old, rendered)
        self.assertIn(first.finished, rendered)
        self.assertIn("not evaluated", rendered)
        with self.assertRaisesRegex(AppError, "already exists"):
            self.gui.export((first, second), output)
        with self.assertRaisesRegex(AppError, "Unsafe report destination"):
            self.gui.export((first, second), self.source / "refused.txt")
        context = self.gui.restore_context(a.id, old, "notes.txt", first)
        review = self.gui.review_restore(context, self.config.restore_dir)
        self.assertEqual(review.output, self.config.restore_dir / "notes.txt")
        restored = self.gui.restore(review)
        self.assertEqual(restored.read_bytes(), b"approved\n")
        self.assertEqual(source.read_text(), "edited source\n")
        self.assertNotEqual(restored.stat().st_ino, (self.config.repository_dir / "snapshots" /
                                                   old / "data/notes.txt").stat().st_ino)
        with self.assertRaisesRegex(AppError, "Output already exists"):
            self.gui.restore(review)

    def test_move_uses_original_transaction_and_invalidates_stale_preview(self):
        a = self.register()
        other_config = self.second()
        other = self.register("Notes", other_config)
        self.gui.baseline(self.gui.review_baseline(a.id))
        self.source.rename(self.root / "offline source")
        with self.assertRaisesRegex(AppError, "Destination already exists"):
            empty = self.root / "occupied"
            empty.mkdir()
            self.gui.review_move(a.id, "repository_dir", empty)
        destination = self.root / "moved repository"
        current, move, plan = self.gui.review_move(a.id, "repository_dir", destination)
        self.gui.rename(current, "Research archive")
        with self.assertRaisesRegex(AppError, "changed since review"):
            self.gui.move(move, plan)
        _, move, plan = self.gui.review_move(a.id, "repository_dir", destination)
        self.gui.move(move, plan)
        self.assertEqual(self.gui.registry.find(a.id).repository, destination)
        self.assertTrue((destination / "baseline.json").is_file())
        self.assertEqual(self.gui.registry.load(self.gui.registry.find(other.id)), other_config)

    def test_backup_errors_preserve_attempt_without_publishing_snapshot(self):
        entry = self.register()
        with patch("integrity_backup.service.shutil.which", return_value=None):
            with self.assertRaisesRegex(AppError, "rsync is missing"):
                self.gui.backup(entry.id)
        with patch("integrity_backup.service.shutil.which", return_value="/usr/bin/rsync"), \
                patch("integrity_backup.service.subprocess.run",
                      return_value=subprocess.CompletedProcess([], 23, b"", b"fixture copy error")):
            with self.assertRaisesRegex(AppError, r"rsync failed \(exit 23\)"):
                self.gui.backup(entry.id)
        self.assertEqual(self.gui.snapshots(entry.id), ())
        self.assertEqual(Repository(self.config).latest_attempt()["outcome"], "failed")
        self.assertEqual(len(self.gui.overview().activity), 2)

    def test_headless_process_never_imports_qt(self):
        env = dict(os.environ, PYTHONPATH=str(PROJECT))
        for key in ("DISPLAY", "WAYLAND_DISPLAY", "QT_QPA_PLATFORM"):
            env.pop(key, None)
        script = ("import sys; from integrity_backup.cli import main; "
                  "code = main(sys.argv[1:]); assert 'PySide6' not in sys.modules; raise SystemExit(code)")
        for args in (["--help"], ["profiles", "status"]):
            result = subprocess.run([sys.executable, "-c", script, *args], cwd=self.root, env=env,
                                    stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)

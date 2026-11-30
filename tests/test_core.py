from dataclasses import replace
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
from unittest.mock import patch
import unittest

from integrity_backup.config import load_config
from integrity_backup.errors import AppError
from integrity_backup.manifests import atomic_json
from integrity_backup.presentation import audit_text, save_report, status_text
from integrity_backup.repository import Repository
from integrity_backup.scanner import scan
from integrity_backup.service import audit, backup, compare_files, create_baseline, free_space, restore, status
from tests.helpers import TemporarySource

LINUX = sys.platform.startswith("linux")
RSYNC = LINUX and shutil.which("rsync") is not None


class ScannerTests(TemporarySource):
    def test_unchanged_adding_deleting_and_spaces(self):
        self.write("team notes.txt")
        initial = scan(self.source).files
        self.assertEqual(initial["team notes.txt"]["size"], len(b"approved\n"))
        self.assertEqual(compare_files(initial, scan(self.source).files)["changed_paths"], 0)
        self.write("added.txt")
        (self.source / "team notes.txt").unlink()
        result = compare_files(initial, scan(self.source).files)
        self.assertEqual(result["totals"]["added"], 1)
        self.assertEqual(result["totals"]["deleted"], 1)
        self.assertEqual(result["changes"][1]["path"], "team notes.txt")

    def test_nested_hidden_file_edit(self):
        path = self.write("nested/.hidden/settings", b"before\n")
        initial = scan(self.source).files
        path.write_bytes(b"after\n")
        result = compare_files(initial, scan(self.source).files)
        self.assertEqual(result["changes"][0]["categories"], ["content-modified"])

    def test_approved_file_without_matching_snapshot_and_mode_must_match(self):
        self.write("approved.txt")
        approved = scan(self.source).files
        self.write("approved.txt", b"edited")
        mismatching = {"id": "same-bytes-wrong-mode", "created_at": "2025-01-01T00:00:00+00:00",
                       "files": {"approved.txt": {**approved["approved.txt"], "mode": 0o777}}}
        result = compare_files(approved, scan(self.source).files, [mismatching])
        self.assertIsNone(result["changes"][0]["snapshot_id"])
        self.assertEqual(result["changes"][0]["recovery"], "No matching snapshot")

    @unittest.skipUnless(LINUX, "ordinary Unix modes require Linux")
    def test_permission_only_and_both_categories(self):
        path = self.write("access.txt")
        initial = scan(self.source).files
        path.chmod(0o600)
        self.assertEqual(compare_files(initial, scan(self.source).files)["changes"][0]["categories"], ["permission-changed"])
        path.write_bytes(b"edited\n")
        self.assertEqual(compare_files(initial, scan(self.source).files)["changes"][0]["categories"], ["content-modified", "permission-changed"])

    @unittest.skipUnless(LINUX, "symlinks/FIFO fixture requires Linux")
    def test_symlinks_and_special_files_skipped(self):
        self.write("regular")
        outside = self.root / "outside"
        outside.write_bytes(b"outside")
        (self.source / "link").symlink_to(outside)
        (self.source / "loop").symlink_to(self.source, target_is_directory=True)
        os.mkfifo(self.source / "pipe")
        scanned = scan(self.source)
        self.assertEqual(set(scanned.files), {"regular"})
        self.assertEqual({item["path"]: item["kind"] for item in scanned.skipped},
                         {"link": "symbolic link", "loop": "symbolic link", "pipe": "special file"})

    @unittest.skipUnless(LINUX and hasattr(os, "geteuid") and os.geteuid() != 0, "requires non-root Linux user")
    def test_unreadable_file_aborts_instead_of_false_deletion(self):
        path = self.write("secret")
        create_baseline(self.config)
        path.chmod(0)
        self.addCleanup(path.chmod, 0o600)
        entry = Path(__file__).resolve().parents[1] / "file_audit_backup.py"
        report = self.root / "audit.txt"
        run = subprocess.run([sys.executable, str(entry), "--config", str(self.config_file()),
                              "audit", "--report", str(report)], capture_output=True, text=True)
        self.assertEqual(run.returncode, 1)
        self.assertIn("Scan failed", run.stderr)
        self.assertIn("secret", run.stderr)
        self.assertEqual(run.stdout, "")
        self.assertFalse(report.exists())


class ConfigurationTests(TemporarySource):
    def test_relative_paths_are_config_relative(self):
        loaded = load_config(self.config_file())
        self.assertEqual(loaded.source_dir, self.source)
        self.assertEqual(loaded.repository_dir, self.config.repository_dir)

    def test_menu_default_restore_directory_is_optional(self):
        path = self.config_file()
        raw = json.loads(path.read_text())
        del raw["restore_dir"]
        path.write_text(json.dumps(raw))
        self.assertIsNone(load_config(path).restore_dir)

    def test_invalid_types_limits_and_overlapping_paths(self):
        for changes in ({"minimum_free_mib": True}, {"minimum_free_mib": -1}, {"overdue_hours": 0},
                        {"overdue_hours": "26"}, {"overdue_hours": float("inf")},
                        {"minimum_free_mib": 10**100}, {"minimum_free_mib": float("nan")},
                        {"source_dir": 12}, {"source_dir": "missing"},
                        {"repository_dir": "source/backups"}, {"repository_dir": "."},
                        {"restore_dir": "source/recovered"}):
            with self.subTest(changes=changes), self.assertRaises(AppError):
                load_config(self.config_file(**changes))


@unittest.skipUnless(LINUX, "live repository locking and restore require Linux")
class BaselineTests(TemporarySource):
    def test_missing_corrupt_and_invalid_baseline(self):
        self.write("file")
        with self.assertRaisesRegex(AppError, "No trusted baseline"):
            audit(self.config)
        create_baseline(self.config)
        baseline_path = Repository(self.config).baseline_path
        valid = baseline_path.read_text()
        for damaged in ("broken JSON", "[]", valid.replace('"version": 2', '"version": true'),
                        valid.replace('"mode": 416', '"mode": 9999'), valid.replace('"files": {', '"wrong": {'),
                        valid.replace('"size":', '"missing-size":')):
            baseline_path.write_text(damaged)
            with self.subTest(damaged=damaged[:40]), self.assertRaises(AppError):
                audit(self.config)
        baseline_path.unlink()
        with self.assertRaises(AppError):
            audit(self.config)

    def test_replace_is_explicit_and_no_changes_reported(self):
        self.write("file")
        create_baseline(self.config)
        with self.assertRaisesRegex(AppError, "already exists"):
            create_baseline(self.config)
        self.assertIn("No changes", audit_text(audit(self.config)))
        create_baseline(self.config, replace=True)

    def test_different_source_rejected(self):
        create_baseline(self.config)
        other = self.root / "other"
        other.mkdir()
        with self.assertRaisesRegex(AppError, "different source"):
            audit(replace(self.config, source_dir=other))

    def test_reports_cannot_pollute_source_or_repository(self):
        for output in (self.source / "report.txt", self.config.repository_dir / "report.txt"):
            with self.assertRaises(AppError):
                save_report(self.config, output, "report")
        output = save_report(self.config, self.root / "reports" / "audit.txt", "report\n")
        self.assertEqual(output.read_text(), "report\n")

    def test_initial_status_uses_metadata_without_scanning(self):
        with patch("integrity_backup.service.scan", side_effect=AssertionError("unexpected scan")):
            text = status_text(status(self.config))
        for phrase in ("No trusted baseline", "no backup yet", "OVERDUE", "none logged"):
            self.assertIn(phrase, text)
        self.assertFalse(self.config.repository_dir.exists())

    def test_status_rejects_nonregular_legacy_attempt_log(self):
        create_baseline(self.config)
        log = self.config.repository_dir / "attempts.jsonl"
        os.mkfifo(log)
        entry = Path(__file__).resolve().parents[1] / "file_audit_backup.py"
        result = subprocess.run(
            [sys.executable, str(entry), "--config", str(self.config_file()), "status"],
            capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn(f"Expected a regular file: {log}", result.stderr)


@unittest.skipUnless(RSYNC, "Linux with real rsync required")
class BackupIntegrationTests(TemporarySource):
    def setUp(self):
        super().setUp()
        self.write("unchanged.txt", b"unchanged\n", 0o644)
        self.edited = self.write("nested/.hidden config", b"approved\n", 0o640)
        self.deleted = self.write("team notes.txt", b"recover these bytes\n", 0o600)
        create_baseline(self.config)

    def test_incremental_same_size_mtime_links_and_deleted_restore(self):
        first = backup(self.config)
        baseline_bytes = Repository(self.config).baseline_path.read_bytes()
        initial = self.edited.stat()
        self.edited.write_bytes(b"modified\n")  # Same length, same restored mtime.
        os.utime(self.edited, ns=(initial.st_atime_ns, initial.st_mtime_ns))
        self.deleted.unlink()
        self.write("new file.txt", b"unapproved\n")
        second = backup(self.config)
        repo = Repository(self.config)
        self.assertEqual(repo.baseline_path.read_bytes(), baseline_bytes)
        self.assertEqual(len(repo.snapshots()), 2)
        old = repo.snapshots_dir / first["id"] / "data"
        new = repo.snapshots_dir / second["id"] / "data"
        self.assertEqual((old / "nested/.hidden config").read_bytes(), b"approved\n")
        self.assertEqual((new / "nested/.hidden config").read_bytes(), b"modified\n")
        self.assertEqual((new / "nested/.hidden config").stat().st_mtime_ns, initial.st_mtime_ns)
        self.assertEqual((old / "unchanged.txt").stat().st_dev, (new / "unchanged.txt").stat().st_dev)
        self.assertEqual((old / "unchanged.txt").stat().st_ino, (new / "unchanged.txt").stat().st_ino)
        self.assertFalse((new / "team notes.txt").exists())
        changes = {c["path"]: c for c in audit(self.config)["changes"]}
        self.assertEqual(changes["nested/.hidden config"]["snapshot_id"], first["id"])
        self.assertEqual(changes["team notes.txt"]["snapshot_id"], first["id"])
        self.assertEqual(changes["new file.txt"]["recovery"], "No approved baseline version")
        self.assertEqual(status(self.config)["latest"]["id"], second["id"])
        output = restore(self.config, first["id"], "team notes.txt", self.config.restore_dir)
        self.assertEqual(output.read_bytes(), b"recover these bytes\n")
        self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)
        self.assertNotEqual(output.stat().st_ino, (old / "team notes.txt").stat().st_ino)
        output.write_bytes(b"independent edit\n")
        self.assertEqual((old / "team notes.txt").read_bytes(), b"recover these bytes\n")
        # The second snapshot is usable too, even though it contains an unapproved edit.
        exported = restore(self.config, second["id"], "nested/.hidden config", self.root / "new-export")
        self.assertEqual(exported.read_bytes(), b"modified\n")

    def test_permission_change_does_not_change_old_snapshot_mode(self):
        first = backup(self.config)
        self.edited.chmod(0o600)
        second = backup(self.config)
        folder = Repository(self.config).snapshots_dir
        self.assertEqual(stat.S_IMODE((folder / first["id"] / "data/nested/.hidden config").stat().st_mode), 0o640)
        self.assertEqual(stat.S_IMODE((folder / second["id"] / "data/nested/.hidden config").stat().st_mode), 0o600)
        self.assertEqual(audit(self.config)["changes"][0]["snapshot_id"], first["id"])

    def test_failed_space_attempt_visible_beside_old_success(self):
        good = backup(self.config)
        minimum = free_space(self.config.repository_dir) / 1048576 + 100
        failing = replace(self.config, minimum_free_mib=minimum)
        with self.assertRaisesRegex(AppError, "Insufficient free space"):
            backup(failing)
        health = status(failing)
        self.assertEqual(health["latest"]["id"], good["id"])
        self.assertEqual(health["attempt"]["outcome"], "failed")
        self.assertTrue(health["low_space"])
        self.assertIn("Latest attempt: failed", status_text(health))
        self.assertEqual(len(Repository(self.config).snapshots()), 1)

    def test_copy_and_verification_failure_publish_nothing(self):
        for failure in ("copy", "disk full", "verification"):
            with self.subTest(failure=failure):
                if failure == "copy":
                    mocked = patch("integrity_backup.service.subprocess.run", return_value=subprocess.CompletedProcess([], 23, b"", b"simulated read error"))
                elif failure == "disk full":
                    mocked = patch("integrity_backup.service.subprocess.run", return_value=subprocess.CompletedProcess([], 11, b"", b"No space left on device"))
                else:
                    mocked = patch("integrity_backup.service.run_rsync", return_value=None)
                with mocked, self.assertRaises(AppError):
                    backup(self.config)
                self.assertEqual(Repository(self.config).snapshots(), [])
                self.assertEqual(status(self.config)["attempt"]["outcome"], "failed")
                self.assertEqual(list(self.config.repository_dir.glob(".staging-*")), [])

    def test_interrupted_backup_leaves_previous_snapshot_and_logs_attempt(self):
        completed = backup(self.config)
        self.edited.write_bytes(b"new source version")
        with patch("integrity_backup.service.run_rsync", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            backup(self.config)
        health = status(self.config)
        self.assertEqual(health["latest"]["id"], completed["id"])
        self.assertEqual(health["attempt"]["error"], "Interrupted by user")
        self.assertFalse(list(self.config.repository_dir.glob(".staging-*")))
        self.assertEqual(len(Repository(self.config).snapshots()), 1)

    def test_unsafe_restore_overwrite_and_corrupt_contents(self):
        saved = backup(self.config)
        identity = saved["id"]
        for name in ("../escape", "/etc/passwd", "nested/../../escape", "nested//file", "C:/escape", "a\\b"):
            with self.subTest(name=name), self.assertRaises(AppError):
                restore(self.config, identity, name, self.config.restore_dir)
        with self.assertRaises(AppError):
            restore(self.config, "../bad", "team notes.txt", self.config.restore_dir)
        for directory in (self.root, self.source, self.source / "child", self.config.repository_dir):
            with self.assertRaises(AppError):
                restore(self.config, identity, "team notes.txt", directory)
        link = self.root / "escape"
        link.symlink_to(self.source, target_is_directory=True)
        with self.assertRaises(AppError):
            restore(self.config, identity, "team notes.txt", link)
        # Also reject a symlink in a nested output path.
        self.config.restore_dir.mkdir()
        (self.config.restore_dir / "nested").symlink_to(self.source, target_is_directory=True)
        with self.assertRaises(AppError):
            restore(self.config, identity, "nested/.hidden config", self.config.restore_dir)
        target = restore(self.config, identity, "team notes.txt", self.root / "separate")
        with self.assertRaisesRegex(AppError, "already exists"):
            restore(self.config, identity, "team notes.txt", target.parent)
        data = Repository(self.config).snapshots_dir / identity / "data/team notes.txt"
        data.write_bytes(b"x" * data.stat().st_size)
        with self.assertRaisesRegex(AppError, "contents do not match"):
            restore(self.config, identity, "team notes.txt", self.root / "corrupt-export")
        self.assertFalse((self.root / "corrupt-export/team notes.txt").exists())
        self.assertEqual(list((self.root / "corrupt-export").glob(".restore-*")), [])
        (data.parent.parent / "manifest.json").write_text("damaged metadata")
        with self.assertRaisesRegex(AppError, "Invalid or unreadable metadata"):
            restore(self.config, identity, "team notes.txt", self.config.restore_dir)

    def test_snapshot_symlink_rejected(self):
        saved = backup(self.config)
        data = Repository(self.config).snapshots_dir / saved["id"] / "data/team notes.txt"
        data.unlink()
        data.symlink_to(self.source / "unchanged.txt")
        with self.assertRaises(AppError):
            restore(self.config, saved["id"], "team notes.txt", self.config.restore_dir)

    def test_repository_lock_blocks_second_process(self):
        entry = Path(__file__).resolve().parents[1] / "file_audit_backup.py"
        path = self.config_file()
        with Repository(self.config).lock():
            result = subprocess.run([sys.executable, str(entry), "--config", str(path), "backup"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 3)
        self.assertIn("Repository is busy", result.stderr)
        self.assertEqual(Repository(self.config).snapshots(), [])

    def test_abandoned_staging_is_ignored_and_left_alone(self):
        abandoned = self.config.repository_dir / ".staging-abandoned"
        abandoned.mkdir()
        (abandoned / "partial").write_text("incomplete")
        self.assertEqual(Repository(self.config).snapshots(), [])
        completed = backup(self.config)
        self.assertTrue((abandoned / "partial").is_file())
        self.assertEqual([s["id"] for s in Repository(self.config).snapshots()], [completed["id"]])

    def test_earlier_manifest_schema_still_supports_recovery(self):
        saved = backup(self.config)
        repo = Repository(self.config)
        for filename, data in ((repo.baseline_path, repo.baseline()),
                               (repo.snapshots_dir / saved["id"] / "manifest.json", saved)):
            data["version"] = 1
            data.pop("skipped")
            for record in data["files"].values():
                record.pop("size")
            atomic_json(filename, data)
        self.edited.write_bytes(b"changed")
        self.assertEqual(audit(self.config)["changes"][0]["snapshot_id"], saved["id"])
        self.assertEqual(restore(self.config, saved["id"], "nested/.hidden config", self.config.restore_dir).read_bytes(), b"approved\n")

    def test_lookup_uses_recorded_creation_not_id_or_directory_time(self):
        first = backup(self.config)
        second = backup(self.config)
        repo = Repository(self.config)
        first["created_at"] = "2025-02-02T00:00:00+00:00"
        second["created_at"] = "2025-01-01T00:00:00+00:00"
        atomic_json(repo.snapshots_dir / first["id"] / "manifest.json", first)
        atomic_json(repo.snapshots_dir / second["id"] / "manifest.json", second)
        self.edited.write_bytes(b"edited")
        self.assertEqual(audit(self.config)["changes"][0]["snapshot_id"], first["id"])

    def test_cli_reports_matching_snapshot_and_changed_audit_exit_zero(self):
        first = backup(self.config)
        self.edited.write_bytes(b"changed")
        second = backup(self.config)
        config_path = self.config_file()
        entry = Path(__file__).resolve().parents[1] / "file_audit_backup.py"
        report = self.root / "reports/audit.txt"
        # Different cwd models cron's environment and proves config-relative paths.
        run = subprocess.run([sys.executable, str(entry), "--config", str(config_path), "audit", "--report", str(report)], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertIn(first["id"], run.stdout)
        self.assertIn(f"Latest verified backup: {second['id']}", run.stdout)
        self.assertIn(first["id"], report.read_text())

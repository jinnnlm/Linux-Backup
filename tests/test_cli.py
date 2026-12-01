from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import unittest
from unittest.mock import patch

from integrity_backup.cli import main
from integrity_backup.config import default_config_path
from integrity_backup.service import backup, create_baseline
from tests.helpers import TemporarySource

ENTRY = Path(__file__).resolve().parents[1] / "file_audit_backup.py"
LINUX = sys.platform.startswith("linux")


class HelpTests(unittest.TestCase):
    def test_help_and_argument_errors_without_config(self):
        for command in ([], ["gui"], ["menu"], ["setup"], ["baseline"], ["audit"], ["backup"],
                        ["snapshots"], ["restore"], ["status"]):
            with self.subTest(command=command), redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as result:
                main(["--config", "does-not-exist.json", *command, "--help"])
            self.assertEqual(result.exception.code, 0)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as result:
            main(["restore"])
        self.assertEqual(result.exception.code, 2)


class ConfigPathTests(TemporarySource):
    def test_xdg_expands_home_and_environment_with_absolute_fallback(self):
        with patch.dict(os.environ, {"HOME": str(self.root), "USERPROFILE": str(self.root), "XDG_CONFIG_HOME": "~/profile"}):
            self.assertEqual(default_config_path(), self.root / "profile/linux-backup/config.json")
        with patch.dict(os.environ, {"XDG_CONFIG_HOME": "$BACKUP_PROFILE", "BACKUP_PROFILE": str(self.root)}):
            self.assertEqual(default_config_path(), self.root / "linux-backup/config.json")
        with patch("pathlib.Path.home", return_value=self.root), patch.dict(os.environ, {"XDG_CONFIG_HOME": "relative"}):
            self.assertEqual(default_config_path(), self.root / ".config/linux-backup/config.json")


@unittest.skipUnless(LINUX, "menu operations require Linux")
class MenuTests(TemporarySource):
    def command(self, *args, inputs=""):
        return subprocess.run([sys.executable, str(ENTRY), "--config", str(self.config_file()), *args],
                              input=inputs, text=True, capture_output=True, timeout=15)

    def test_invalid_choice_recovers_and_menu_audit_matches_command(self):
        self.write("lab notes.txt")
        self.assertEqual(self.command("baseline").returncode, 0)
        self.write("lab notes.txt", b"edited\n")
        cli = self.command("audit")
        menu = self.command("menu", inputs="invalid\n2\n4\n6\n7\n")
        self.assertEqual((cli.returncode, menu.returncode), (0, 0), menu.stderr)
        self.assertIn("Invalid selection", menu.stdout)
        self.assertIn(cli.stdout, menu.stdout)
        self.assertIn("No completed snapshots yet", menu.stdout)
        self.assertIn("Latest attempt: none logged", menu.stdout)
        self.assertIn("Menu closed.", menu.stdout)

    def test_baseline_replacement_requires_confirmation(self):
        self.write("notes.txt")
        result = self.command("menu", inputs="1\n7\n")
        self.assertIn("Trusted baseline saved", result.stdout)
        baseline = self.config.repository_dir / "baseline.json"
        approved = baseline.read_bytes()
        self.write("notes.txt", b"changed")
        declined = self.command("menu", inputs="1\nno\n7\n")
        self.assertIn("replacement cancelled", declined.stdout)
        self.assertEqual(baseline.read_bytes(), approved)
        accepted = self.command("menu", inputs="1\nyes\n2\n7\n")
        self.assertIn("No changes", accepted.stdout)
        self.assertNotEqual(baseline.read_bytes(), approved)

    def test_eof_and_keyboard_interrupt_are_clean(self):
        result = self.command("menu")
        self.assertEqual(result.returncode, 0)
        self.assertIn("end of input", result.stdout)
        with patch("builtins.input", side_effect=KeyboardInterrupt), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
            self.assertEqual(main(["--config", str(self.config_file()), "menu"]), 130)
        self.assertEqual(err.getvalue().strip(), "Stopped.")

    @unittest.skipUnless(shutil.which("rsync"), "real rsync required")
    def test_restore_review_default_destination_and_menu_backup(self):
        path = self.write("nested/team notes.txt", b"approved\n", 0o640)
        create_baseline(self.config)
        first = backup(self.config)
        path.write_bytes(b"edited\n")
        choice = f"5\n{first['id']}\nnested/team notes.txt\n\n"
        result = self.command("menu", inputs=f"3\n{choice}no\n7\n")
        self.assertIn("Verified backup published", result.stdout)
        self.assertIn(f"Snapshot: {first['id']}", result.stdout)
        self.assertIn("File: 'nested/team notes.txt'", result.stdout)
        self.assertIn(f"Destination folder: {self.config.restore_dir}", result.stdout)
        self.assertIn("Restore cancelled", result.stdout)
        self.assertFalse(self.config.restore_dir.exists())
        result = self.command("menu", inputs=f"{choice}yes\n7\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Verified file restored", result.stdout)
        output = self.config.restore_dir / "nested/team notes.txt"
        self.assertEqual(output.read_bytes(), b"approved\n")
        self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o640)


@unittest.skipUnless(LINUX, "setup and installed CLI operations require Linux")
class SetupTests(TemporarySource):
    def setUp(self):
        super().setUp()
        self.profile = self.root / "XDG config"
        self.settings = self.profile / "linux-backup/config.json"
        self.cwd = self.root / "unrelated"
        self.cwd.mkdir()

    def invoke(self, *args, inputs="", executable=(sys.executable, str(ENTRY)), **env):
        return subprocess.run([*executable, *args], input=inputs, cwd=self.cwd, text=True, capture_output=True,
                              env={**os.environ, "XDG_CONFIG_HOME": str(self.profile), **env}, timeout=15)

    def values(self, source=None, repository=None, floor="", hours=""):
        return "\n".join([str(source or self.source), str(repository or self.config.repository_dir),
                          str(self.config.restore_dir), floor, hours, ""])

    def test_default_config_legacy_menu_and_explicit_override_from_elsewhere(self):
        (self.cwd / "config.json").write_text("decoy invalid config")
        self.assertEqual(self.invoke("setup", inputs=self.values()).returncode, 0)
        raw = json.loads(self.settings.read_text())
        self.assertEqual((raw["minimum_free_mib"], raw["overdue_hours"]), (100, 26))
        result = self.invoke("menu", inputs="1\n6\n7\n")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Select Backup Profile", result.stdout)
        self.assertIn("Default [default]", result.stdout)
        self.assertIn(f"Monitored folder: {self.source}", result.stdout)
        other = self.root / "other source"
        other.mkdir()
        explicit = self.config_file(source_dir=other.name)
        result = self.invoke("--config", str(explicit), "status")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"Monitored folder: {other}", result.stdout)
        invalid = self.invoke("--config", "config.json", "status")
        self.assertEqual(invalid.returncode, 1)
        self.assertIn("Cannot read configuration", invalid.stderr)

    def test_setup_preserves_config_on_decline_bad_values_or_eof(self):
        self.assertEqual(self.invoke("setup", inputs=self.values()).returncode, 0)
        before = self.settings.read_bytes()
        cases = [("no\n", 0, "Setup cancelled"),
                 ("yes\n" + self.values(repository=self.source / "backups"), 1, "disjoint"),
                 ("yes\n" + self.values(hours="0"), 1, "overdue_hours"),
                 ("yes\n", 1, "end of input")]
        for data, code, message in cases:
            with self.subTest(message=message):
                result = self.invoke("setup", inputs=data)
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertIn(message, result.stdout + result.stderr)
                self.assertEqual(self.settings.read_bytes(), before)
        result = self.invoke("setup", inputs="yes\n" + self.values(floor="3", hours="12"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(self.settings.read_bytes())["overdue_hours"], 12)

    def test_interrupted_config_write_preserves_existing_file(self):
        self.assertEqual(self.invoke("setup", inputs=self.values()).returncode, 0)
        before = self.settings.read_bytes()
        saved_files = set(self.settings.parent.iterdir())
        with patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.profile)}), \
                patch("builtins.input", side_effect=["yes", *self.values(floor="2").splitlines()]), \
                patch("integrity_backup.manifests.os.replace", side_effect=KeyboardInterrupt), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(main(["setup"]), 130)
        self.assertEqual(self.settings.read_bytes(), before)
        self.assertEqual(set(self.settings.parent.iterdir()), saved_files)

    def test_missing_config_does_not_prompt_unattended_backup_but_menu_offers_profile(self):
        result = self.invoke("backup", inputs="yes\n")
        self.assertEqual(result.returncode, 1)
        self.assertIn("linux-backup --config", result.stderr)
        self.assertNotIn("Run setup now", result.stdout)
        self.assertFalse(self.settings.exists())
        with patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.profile), "HOME": str(self.root)}), \
                patch("builtins.input", side_effect=["a", "My notes", str(self.source), "", "yes", "q"]) as prompts, \
                redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["menu"]), 0)
        self.assertIn("profile number or action", prompts.call_args_list[0].args[0])
        self.assertIn("Saved Backup Profile: My notes", out.getvalue())
        self.assertIn("Menu closed", out.getvalue())
        self.assertFalse(self.settings.exists())

    def test_cli_missing_rsync_logs_failure_without_snapshot(self):
        self.write("notes.txt")
        path = self.config_file()
        result = self.invoke("--config", str(path), "backup", PATH=str(self.cwd))
        self.assertEqual(result.returncode, 1)
        self.assertIn("rsync is missing", result.stderr)
        health = self.invoke("--config", str(path), "status")
        self.assertIn("no backup yet", health.stdout)
        self.assertIn("Latest attempt: failed", health.stdout)

    @unittest.skipUnless(os.environ.get("CIT244_TEST_INSTALLED"), "set CIT244_TEST_INSTALLED to a fresh pipx executable")
    def test_installed_entry_point_uses_xdg_from_another_directory(self):
        legacy = Path(os.environ["CIT244_TEST_INSTALLED"])
        self.assertEqual(self.invoke("setup", inputs=self.values(), executable=(legacy,)).returncode, 0)
        for binary in (legacy, legacy.with_name("traceback")):
            with self.subTest(binary=binary.name):
                help_text = self.invoke("--help", executable=(binary,))
                self.assertEqual(help_text.returncode, 0, help_text.stderr)
                self.assertIn("TraceBack", help_text.stdout)
                result = self.invoke("menu", inputs="1\n6\n7\n", executable=(binary,))
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("TraceBack", result.stdout)
                self.assertIn("Select Backup Profile", result.stdout)
                self.assertIn(f"Monitored folder: {self.source}", result.stdout)
                status = self.invoke("--profile", "default", "status", executable=(binary,))
                self.assertEqual(status.returncode, 0, status.stderr)
                self.assertIn(str(self.source), status.stdout)
        for name in ("linux-backup-gui", "traceback-gui"):
            with self.subTest(binary=name):
                help_text = self.invoke("--help", executable=(legacy.with_name(name),))
                self.assertEqual(help_text.returncode, 0, help_text.stderr)
                self.assertIn("TraceBack", help_text.stdout)
                self.assertIn("--profile", help_text.stdout)
                self.assertIn("--config", help_text.stdout)


@unittest.skipUnless(LINUX, "desktop launcher targets Linux")
class LauncherTests(TemporarySource):
    def test_generates_absolute_paths_and_only_updates_its_own_launcher(self):
        script = ENTRY.parent / "scripts/install_launcher.py"
        binary = self.root / "pipx bin 100%" / "linux-backup-gui"
        binary.parent.mkdir()
        binary.symlink_to(sys.executable)
        branded = binary.with_name("traceback-gui")
        branded.symlink_to(sys.executable)
        data = self.root / "desktop profile"
        apps = data / "applications"
        apps.mkdir(parents=True)
        other = apps / "unrelated.desktop"
        other.write_text("unchanged")
        env = {**os.environ, "XDG_DATA_HOME": str(data), "PIPX_BIN_DIR": str(binary.parent)}
        launcher = apps / "linux-backup.desktop"
        launcher.write_text("# Managed by the Linux Backup launcher installer\n[Desktop Entry]\nName=Linux Backup\n")

        def install(*arguments):
            return subprocess.run([sys.executable, script, *arguments], cwd=self.root,
                                  env=env, text=True, capture_output=True, timeout=10)

        result = install(binary)
        self.assertEqual(result.returncode, 0, result.stderr)
        content = launcher.read_text()
        self.assertIn(f'Exec=/usr/bin/env "{str(binary).replace("%", "%%")}"\n', content)
        self.assertIn(f"TryExec={binary}\n", content)
        self.assertIn("Name=TraceBack\n", content)
        self.assertIn("StartupWMClass=Linux Backup\n", content)
        self.assertIn("Terminal=false\n", content)
        icon = data / "linux-backup/traceback-icon.png"
        self.assertIn(f"Icon={icon}\n", content)
        master = ENTRY.parent / "integrity_backup/gui/resources/traceback-icon.png"
        self.assertEqual(icon.read_bytes(), master.read_bytes())
        self.assertEqual(install().returncode, 0)
        self.assertIn(f"TryExec={branded}\n", launcher.read_text())
        updated = launcher.read_bytes()
        self.assertEqual(install().returncode, 0)
        self.assertEqual(launcher.read_bytes(), updated)
        self.assertEqual(set(apps.glob("*.desktop")), {launcher, other})
        self.assertEqual(other.read_text(), "unchanged")
        launcher.write_text("unmanaged entry")
        self.assertEqual(install(binary).returncode, 1)
        self.assertEqual(launcher.read_text(), "unmanaged entry")

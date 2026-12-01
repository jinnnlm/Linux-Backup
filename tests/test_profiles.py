"""Backup Profile integration using private homes, catalogs, and repositories."""
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

from integrity_backup import service
from integrity_backup.cli import main
from integrity_backup.config import Config
from integrity_backup.coordination import LOCK
from integrity_backup.errors import AppError, RepositoryBusy
from integrity_backup.manifests import atomic_json, utc_now
from integrity_backup.profiles import ProfileRegistry, new_id, storage_prefix
from integrity_backup.repository import Repository
from integrity_backup.service import create_baseline
from tests.helpers import TemporarySource

ENTRY = Path(__file__).resolve().parents[1] / "file_audit_backup.py"
LINUX = sys.platform.startswith("linux")
RSYNC = LINUX and shutil.which("rsync") is not None


class StoragePrefixTests(unittest.TestCase):
    def test_sanitizes_names_and_bounds_the_ascii_prefix(self):
        cases = {
            "Durban 2026": "Durban-2026",
            "../Draft \\ Notes?!": "Draft-Notes",
            "Café Études": "Cafe-Etudes",
            "研究計画": "Profile",
            "...///": "Profile",
            "A" * 80: "A" * 48,
            "A" * 47 + " / B": "A" * 47,
        }
        for name, expected in cases.items():
            with self.subTest(name=name):
                self.assertEqual(storage_prefix(name), expected)


@unittest.skipUnless(LINUX, "Backup Profile integration needs Linux")
class ProfileTests(TemporarySource):
    def setUp(self):
        super().setUp()
        self.root = self.root.resolve()
        self.home = self.root / "home"
        self.home.mkdir()
        self.cwd = self.root / "other directory"
        self.cwd.mkdir()
        isolated = patch.dict(os.environ, {"HOME": str(self.home), "XDG_CONFIG_HOME": str(self.root / "cfg")})
        isolated.start()
        self.addCleanup(isolated.stop)
        self.registry = ProfileRegistry()

    def fixture(self, key):
        folder = self.root / key
        source = folder / "working files"
        source.mkdir(parents=True)
        (source / "notes.txt").write_text(f"approved {key}\n")
        return Config(source, folder / "repository", folder / "restored", 0)

    def add(self, name, config=None):
        config = config or self.fixture(name)
        return self.registry.add(new_id(), name, config), config

    def invoke(self, *args, inputs=""):
        run = subprocess.run([sys.executable, str(ENTRY), *args], cwd=self.cwd,
                             input=inputs, capture_output=True, text=True, timeout=20)
        return run.returncode, run.stdout, run.stderr

    def call(self, *args):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_five_profiles_remain_in_place_and_switch_with_stable_ids(self):
        names = ("Zebra Project", "Pictures", "Documents", "Thesis Draft", "School Work")
        with patch("integrity_backup.service.scan", side_effect=AssertionError("registry must not scan")):
            pairs = [self.add(name) for name in names]
        code, listing, _ = self.invoke("profiles")
        self.assertEqual(code, 0)
        self.assertEqual(len(listing.splitlines()), 5)
        for entry, config in pairs:
            self.assertIn(f"{entry.name} [{entry.id}]", listing)
            self.assertIn(str(config.source_dir), listing)
            self.assertFalse(config.repository_dir.exists())
            self.assertFalse(config.restore_dir.exists())

        code, menu, err = self.invoke("menu", inputs="abc\n1\n8\n9\n5\n8\n7\n")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Invalid selection", menu)
        self.assertEqual(menu.count("Select Backup Profile"), 3)  # Initial, invalid-choice retry, switch.
        self.assertIn(f"linux-backup --profile {pairs[2][0].id} backup", menu)
        self.assertIn(f"linux-backup --profile {pairs[0][0].id} backup", menu)
        self.assertTrue(all(not cfg.repository_dir.exists() for _, cfg in pairs))

        zebra_id = pairs[0][0].id
        self.add("A New Folder")  # Changes all displayed indexes, without changing IDs.
        code, target, err = self.invoke("--profile", zebra_id, "status")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Zebra Project", target)
        self.assertNotIn("A New Folder", target)
        self.assertNotIn("Choose", target)

    def test_wizard_suggests_paths_accepts_spaces_and_cancel_does_not_write(self):
        config = self.fixture("Existing Thesis")
        answer = f"a\nThesis Draft\n{config.source_dir}\n\n"
        code, out, _ = self.invoke("menu", inputs=answer + "no\nq\n")
        self.assertEqual(code, 0)
        self.assertIn("cancelled", out)
        self.assertFalse(self.registry.catalog.exists())
        code, out, _ = self.invoke("menu", inputs=answer + "yes\nq\n")
        self.assertEqual(code, 0)
        entry, = self.registry.entries()
        self.assertIn(f"Saved Backup Profile: Thesis Draft [{entry.id}]", out)
        self.assertIn("Create Baseline approves", out)
        self.assertIn("Run Backup stores", out)
        self.assertEqual(entry.source, config.source_dir)
        folder = f"Thesis-Draft-{entry.id}"
        self.assertEqual(entry.repository, self.home / "Backups/LinuxBackup" / folder)
        self.assertEqual(entry.restore, self.home / "Recovered/LinuxBackup" / folder)
        self.assertIn(f"Suggested backup repository: {entry.repository}", out)
        self.assertIn(f"Suggested restore destination: {entry.restore}", out)
        saved = self.registry.load(entry)
        self.assertEqual((saved.repository_dir, saved.restore_dir), (entry.repository, entry.restore))
        self.assertFalse(entry.repository.exists())
        self.assertEqual((config.source_dir / "notes.txt").read_text(), "approved Existing Thesis\n")
        self.assertFalse(self.registry.legacy.exists())

    def test_wizard_uses_distinct_ids_when_readable_prefixes_match(self):
        names = ("Lab & Work", "Lab Work", "研究計画")
        for index, name in enumerate(names):
            source = self.fixture(f"Source {index}").source_dir
            code, _, err = self.invoke("profiles", "add", inputs=f"{name}\n{source}\n\nyes\n")
            self.assertEqual((code, err), (0, ""))
        entries = {entry.name: entry for entry in self.registry.entries()}
        self.assertEqual(len({entry.id for entry in entries.values()}), 3)
        for name, prefix in zip(names, ("Lab-Work", "Lab-Work", "Profile")):
            entry = entries[name]
            folder = f"{prefix}-{entry.id}"
            self.assertEqual(entry.repository, self.home / "Backups/LinuxBackup" / folder)
            self.assertEqual(entry.restore, self.home / "Recovered/LinuxBackup" / folder)

    @unittest.skipUnless(RSYNC, "real rsync required")
    def test_id_only_profile_keeps_saved_paths_and_existing_snapshot(self):
        identity = "5c37737bd4a7"
        config = replace(
            self.fixture("Old source"),
            repository_dir=self.home / "Backups/LinuxBackup" / identity,
            restore_dir=self.home / "Recovered/LinuxBackup" / identity,
        )
        entry = self.registry.add(identity, "Durban", config)
        create_baseline(config)
        snapshot = service.backup(config)["id"]
        config.restore_dir.mkdir(parents=True)
        (config.restore_dir / "older export.txt").write_text("Already recovered\n")
        saved = self.registry.config_path(identity).read_bytes()
        before = {path: path.read_bytes() for directory in (config.repository_dir, config.restore_dir)
                  for path in directory.rglob("*") if path.is_file()}
        (config.source_dir / "notes.txt").write_text("Edited source\n")

        other_source = self.fixture("Distinct source").source_dir
        code, _, err = self.invoke("profiles", "add", inputs=f"Durban Notes\n{other_source}\n\nyes\n")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.registry.find(identity), entry)
        code, details, err = self.invoke("--profile", identity, "menu", inputs="8\n7\n")
        self.assertEqual((code, err), (0, ""))
        for detail in (f"Durban [{identity}]", str(config.source_dir), str(config.repository_dir),
                       str(config.restore_dir), f"linux-backup --profile {identity} backup"):
            self.assertIn(detail, details)
        code, audit, err = self.invoke("--profile", identity, "audit")
        self.assertEqual((code, err), (0, ""))
        self.assertIn(f"Approved-version snapshot: {snapshot}", audit)
        self.assertEqual(self.registry.config_path(identity).read_bytes(), saved)
        self.assertEqual({path: path.read_bytes() for directory in (config.repository_dir, config.restore_dir)
                          for path in directory.rglob("*") if path.is_file()}, before)
        self.assertFalse(config.repository_dir.with_name(f"Durban-{identity}").exists())
        self.assertFalse(config.restore_dir.with_name(f"Durban-{identity}").exists())

    def test_duplicate_sources_names_thresholds_and_unsafe_paths(self):
        entry, config = self.add("Thesis Draft")
        other = self.fixture("Other")
        invalid = [
            ("", other, "1 to 80"),
            ("Bad\x1b name", other, "control characters"),
            ("thesis   draft", other, "already used"),
            ("Different", replace(other, source_dir=config.source_dir), f"Source already registered as {entry.name}"),
            ("Different", replace(other, source_dir=self.root / "missing"), "missing or unavailable"),
            ("Different", replace(other, overdue_hours=0), "greater than zero"),
            ("Different", replace(other, minimum_free_mib=float("inf")), "finite"),
            ("Different", replace(other, repository_dir=other.source_dir / "backups"), "disjoint"),
            ("Different", replace(other, repository_dir=config.repository_dir / "nested"), "Unsafe overlap"),
            ("Different", replace(other, restore_dir=config.source_dir / "nested"), "Unsafe overlap"),
            ("Different", replace(other, repository_dir=self.registry.root / "profiles"), "Unsafe overlap"),
        ]
        raw = self.registry.catalog.read_bytes()
        for name, candidate, message in invalid:
            with self.subTest(name=name, message=message), self.assertRaisesRegex(AppError, message):
                self.registry.add(new_id(), name, candidate)
        (config.repository_dir / "folder").mkdir(parents=True)
        with self.assertRaisesRegex(AppError, "Unsafe overlap"):
            self.registry.add(new_id(), "Overlaps", replace(other, source_dir=config.repository_dir / "folder"))
        other.repository_dir.mkdir()
        (other.repository_dir / "unknown data").write_text("someone else's data")
        with self.assertRaisesRegex(AppError, "identity is missing"):
            self.registry.add(new_id(), "Do not adopt", other)
        self.assertEqual(self.registry.catalog.read_bytes(), raw)

    def test_catalog_write_failure_interruption_and_lock_leave_existing_data(self):
        old, config = self.add("Old")
        new = self.fixture("New")
        before = self.registry.catalog.read_bytes()
        for error in (OSError("disk full"), KeyboardInterrupt()):
            def write(path, data, **kwargs):
                if path == self.registry.catalog:
                    raise error
                atomic_json(path, data, **kwargs)

            with self.subTest(error=type(error)), patch("integrity_backup.profiles.atomic_json", side_effect=write):
                with self.assertRaises(type(error)):
                    self.registry.add(new_id(), "New", new)
                self.assertEqual(self.registry.catalog.read_bytes(), before)
                self.assertEqual(self.registry.load(old), config)
        with self.registry.write_lock():
            args = f"New\n{new.source_dir}\n\nyes\n"
            code, _, error = self.invoke("profiles", "add", inputs=args)
            self.assertEqual(code, 3)
            self.assertIn("catalog is busy", error)
        self.assertEqual(self.invoke("profiles", "add", inputs=args)[0], 0)
        self.assertEqual({entry.name for entry in self.registry.entries()}, {"New", "Old"})

    def test_empty_catalog_and_syntax_errors_do_not_read_configuration(self):
        self.assertEqual(self.invoke("profiles", "status")[0], 0)
        code, _, err = self.invoke("profiles", "audit", "--all")
        self.assertEqual(code, 1)
        self.assertIn("No Backup Profiles configured", err)
        self.registry.catalog.parent.mkdir(parents=True, exist_ok=True)
        self.registry.catalog.write_text("not JSON")
        for arguments in [
            ("profiles", "audit"), ("profiles", "audit", "--ids"),
            ("profiles", "audit", "--all", "--ids", "unknown"),
            ("--profile", "unknown", "--config", "bad.json", "backup"),
            ("--profile", "unknown", "profiles", "status"),
            ("--config", "bad.json", "profiles", "audit", "--all"),
        ]:
            with self.subTest(arguments=arguments):
                self.assertEqual(self.invoke(*arguments)[0], 2)
        for arguments in [("profiles",), ("profiles", "status"), ("profiles", "audit", "--all")]:
            code, _, err = self.invoke(*arguments)
            self.assertEqual(code, 1)
            self.assertIn("Invalid Backup Profile catalog", err)
        code, out, _ = self.invoke("--config", str(self.config_file()), "menu", inputs="6\n7\n")
        self.assertEqual(code, 0)
        self.assertIn("Explicit Configuration", out)
        self.assertIn("Latest attempt: none logged", out)

    def test_unavailable_and_bad_configs_allow_other_selection(self):
        unavailable, dead = self.add("A Unavailable")
        bad, _ = self.add("B Bad")
        ok, usable = self.add("C Usable")
        dead.source_dir.rename(dead.source_dir.with_name("offline"))
        path = self.registry.config_path(bad.id)
        path.write_text("malformed config")
        code, menu, err = self.invoke("menu", inputs="1\n2\n3\n6\n7\n")
        self.assertEqual(code, 0)
        self.assertIn(f"{unavailable.name} [{unavailable.id}] is unavailable", err)
        self.assertIn(f"{bad.name} [{bad.id}] is unavailable", err)
        self.assertIn(f"Backup Profile: {ok.name} [{ok.id}]", menu)
        self.assertIn("latest", menu.lower())
        self.assertEqual(self.invoke("--profile", "unknown", "status")[0], 1)
        create_baseline(usable)
        code, out, _ = self.invoke("profiles", "audit", "--ids", bad.id, ok.id)
        self.assertEqual(code, 1)
        self.assertIn(f"{bad.name} [{bad.id}]: ERROR — not evaluated", out)
        self.assertIn(f"{ok.name} [{ok.id}]: OK", out)

    def test_invalid_legacy_config_does_not_prevent_new_profiles(self):
        self.registry.legacy.parent.mkdir(parents=True)
        self.registry.legacy.write_text("not JSON")
        code, out, err = self.invoke("menu", inputs=f"a\nNew Profile\n{self.source}\n\nyes\nq\n")
        self.assertEqual(code, 0)
        self.assertIn("Saved Backup Profile: New Profile", out)
        self.assertIn("Could not register the legacy default", err)
        self.assertEqual(self.registry.legacy.read_text(), "not JSON")
        # A repaired legacy config for the same source still cannot duplicate it.
        saved = self.registry.entries()[0]
        self.registry.legacy.write_bytes(self.registry.config_path(saved.id).read_bytes())
        self.assertEqual(self.invoke("menu", inputs="q\n")[0], 0)
        self.assertEqual(self.registry.entries(), [saved])

    @unittest.skipUnless(RSYNC, "real rsync required")
    def test_legacy_relative_registration_and_fixed_unattended_targets(self):
        saved = self.fixture("Legacy data")
        parent = self.registry.legacy.parent
        parent.mkdir(parents=True)
        # The original config and profile settings use different directories.
        old = {key: os.path.relpath(value, parent) for key, value in {
            "source_dir": saved.source_dir, "repository_dir": saved.repository_dir, "restore_dir": saved.restore_dir,
        }.items()}
        old.update(minimum_free_mib=0)
        self.registry.legacy.write_text(json.dumps(old))
        before = self.registry.legacy.read_bytes()
        create_baseline(saved)
        older = service.backup(saved)["id"]
        config = self.fixture("Another folder")
        answers = ("Another folder", str(config.source_dir), "c", str(config.repository_dir),
                   str(config.restore_dir), "0", "26", "yes", "")
        code, _, err = self.invoke("profiles", "add", inputs="\n".join(answers))
        self.assertEqual((code, err), (0, ""))
        other, = self.registry.entries()
        self.assertEqual(self.registry.load(other), config)
        self.assertEqual(self.invoke("menu", inputs="1\n9\n2\n7\n")[0], 0)
        self.assertEqual(self.invoke("menu", inputs="q\n")[0], 0)
        default = self.registry.find("default")
        self.assertEqual(self.registry.load(default), saved)
        self.assertEqual(len(self.registry.entries()), 2)
        code, out, _ = self.invoke("--profile", "default", "snapshots")
        self.assertEqual(code, 0)
        self.assertIn(older, out)
        self.assertIn("No changes", self.invoke("--profile", "default", "audit")[1])
        self.assertEqual(self.registry.legacy.read_bytes(), before)
        self.assertFalse(config.repository_dir.exists())
        self.assertEqual(self.invoke("--profile", other.id, "backup")[0], 0)
        self.assertEqual(len(Repository(config).snapshots()), 1)
        self.assertEqual(len(Repository(saved).snapshots()), 1)
        self.assertEqual(self.registry.load(other), config)
        self.registry.catalog.write_text("broken catalog")
        self.assertEqual(self.invoke("backup")[0], 0)
        self.assertEqual(self.invoke("--config", str(self.registry.legacy), "backup")[0], 0)
        self.assertEqual(len(Repository(saved).snapshots()), 3)

    def test_all_and_interactive_selection_validate_and_deduplicate(self):
        pairs = [self.add(f"Profile {index}") for index in range(5)]
        for _, cfg in pairs:
            create_baseline(cfg)
        code, out, err = self.invoke("profiles", "audit", "--all")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.count("OK — 0 unique changed paths"), 5)
        code, out, err = self.invoke("profiles", "audit", "--ids", pairs[0][0].id, "unknown")
        self.assertEqual(code, 1)
        self.assertIn("Unknown Backup Profile ID", err)
        self.assertNotIn("Observation started", out)
        code, out, err = self.invoke("menu", inputs="u\n1,999\n1,3,3\n\nu\n\nu\nall\nq\nq\n")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Invalid selection", out)
        self.assertEqual(out.count("Observation started:"), 2)
        self.assertEqual(out.count("Audit cancelled."), 2)

    def test_overview_handles_legacy_attempt_and_continues_after_damaged_metadata(self):
        old, legacy = self.add("A Legacy")
        bad, broken = self.add("B Damaged")
        last, _ = self.add("C Available")
        for config in (legacy, broken):
            create_baseline(config)
        attempt = {"version": 1, "source": str(legacy.source_dir), "time": utc_now(),
                   "outcome": "failed", "error": "legacy failed attempt"}
        (legacy.repository_dir / "attempts.jsonl").write_text(json.dumps(attempt) + "\n")
        (broken.repository_dir / "attempts").write_text("unexpected file")
        code, out, err = self.invoke("profiles", "status")
        self.assertEqual((code, err), (1, ""))
        self.assertIn(f"{old.name} [{old.id}]", out)
        self.assertIn("legacy failed attempt", out)
        self.assertIn(f"{bad.name} [{bad.id}]", out)
        self.assertIn("Expected an attempt metadata directory", out)
        self.assertIn(f"{last.name} [{last.id}]", out)

    def test_partial_errors_lock_precedence_and_interruption(self):
        pairs = [self.add(name) for name in ("A", "B", "C")]
        ids = [entry.id for entry, _ in pairs]
        for _, cfg in pairs[:2]:
            create_baseline(cfg)
        code, out, _ = self.call("profiles", "audit", "--ids", ids[2], ids[0])
        self.assertEqual(code, 1)
        self.assertIn("No trusted baseline", out)
        self.assertIn(f"A [{ids[0]}]: OK", out)
        self.assertIn(f"C [{ids[2]}]: ERROR — not evaluated", out)
        self.assertNotIn(f"C [{ids[2]}]: OK", out)
        with patch("integrity_backup.service.audit", side_effect=RepositoryBusy("busy")):
            self.assertEqual(self.call("profiles", "audit", "--all")[0], 3)
        with patch("integrity_backup.service.audit", side_effect=[RepositoryBusy("busy"), AppError("bad metadata"), RepositoryBusy("busy")]):
            self.assertEqual(self.call("profiles", "audit", "--all")[0], 1)
        result = service.audit(pairs[0][1])
        report = self.root / "not-published.txt"
        with patch("integrity_backup.service.audit", side_effect=[result, KeyboardInterrupt()]) as audit:
            code, out, _ = self.call("profiles", "audit", "--all", "--report", str(report))
        self.assertEqual(code, 130)
        self.assertEqual(audit.call_count, 2)
        self.assertIn(f"A [{ids[0]}]: OK", out)
        for identity in ids[1:]:
            self.assertIn(f"[{identity}]: INCOMPLETE", out)
        self.assertFalse(report.exists())

    def test_report_checks_every_profile_and_write_failure_leaves_no_partial_file(self):
        a, config = self.add("A")
        b, other = self.add("B")
        create_baseline(config)
        folder = self.root / "report-folder"
        folder.mkdir()
        link = self.root / "linked"
        link.symlink_to(folder, target_is_directory=True)
        for path in (other.source_dir / "audit.txt", other.repository_dir / "audit.txt",
                     other.restore_dir / "audit.txt", self.registry.catalog, self.registry.root / "new.txt", link / "x.txt"):
            with self.subTest(path=path), patch("integrity_backup.service.scan", side_effect=AssertionError("preflight before scan")):
                self.assertEqual(self.call("profiles", "audit", "--ids", a.id, "--report", str(path))[0], 1)
        report = folder / "combined.txt"
        with patch("integrity_backup.presentation.os.link", side_effect=OSError("write failed")):
            code, out, err = self.call("profiles", "audit", "--ids", a.id, "--report", str(report))
        self.assertEqual(code, 1)
        self.assertIn("Audit summary", out)
        self.assertIn("report was not saved", err)
        self.assertEqual(list(folder.iterdir()), [])

        self.registry.config_path(b.id).write_text("bad config")
        with patch("integrity_backup.service.scan", side_effect=AssertionError("preflight before scan")):
            code, _, err = self.call("profiles", "audit", "--ids", a.id, "--report", str(report))
        self.assertEqual(code, 1)
        self.assertIn("Cannot verify report destination", err)
        self.assertFalse(report.exists())

    def test_catalog_lock_is_not_held_during_audit_and_report_rechecks_new_entries(self):
        entry, config = self.add("Existing")
        create_baseline(config)
        new = self.fixture("New")
        report = new.source_dir / "audit.txt"
        outcome = service.audit(config)

        def audit_then_add(_config):
            self.add("New", new)  # Acquires the same registry's write lock.
            return outcome

        with patch("integrity_backup.service.audit", side_effect=audit_then_add):
            code, out, err = self.call("profiles", "audit", "--ids", entry.id, "--report", str(report))
        self.assertEqual(code, 1)
        self.assertEqual(out.count("Observation started:"), 1)
        self.assertIn("Unsafe report destination", err)
        self.assertFalse(report.exists())

    @unittest.skipUnless(RSYNC, "real rsync required")
    def test_overview_and_selected_report_isolate_results_and_stored_data(self):
        pairs = [self.add(f"Profile {index}") for index in range(5)]
        (a, alpha), (_, empty), (b, beta), (offline, gone), (bad, broken) = pairs
        for cfg in (alpha, beta, gone):
            create_baseline(cfg)
        older_a = service.backup(alpha)["id"]
        older_b = service.backup(beta)["id"]
        for cfg in (alpha, beta):
            edited = cfg.source_dir / "notes.txt"
            edited.write_text("edited content\n")
            edited.chmod(0o600)
            # Ensure a permission change regardless of the fixture user's umask.
            baseline = Repository(cfg).baseline()
            edited.chmod(0o644 if baseline["files"]["notes.txt"]["mode"] != 0o644 else 0o600)
        service.backup(alpha)
        Repository(alpha).record_attempt("failed", error="controlled failure")
        gone.source_dir.rename(gone.source_dir.with_name("unmounted"))
        create_baseline(broken)
        Repository(broken).baseline_path.write_text("damaged metadata")

        tracked = [self.registry.root, *(cfg.repository_dir for _, cfg in pairs)]
        def contents():
            return {path: (path.read_bytes(), path.stat().st_mode) for root in tracked
                    for path in root.rglob("*") if path.is_file() and path.name not in (LOCK, ".profiles.lock")}

        before = contents()
        with patch("integrity_backup.service.scan", side_effect=AssertionError("status must not scan")), \
                patch("integrity_backup.service.run_rsync", side_effect=AssertionError("status must not copy")):
            code, out, _ = self.call("profiles", "status")
        self.assertEqual(code, 1)
        self.assertEqual(out.count("Backup Profile:"), 5)
        for phrase in ("controlled failure", "Recent recovery point", "Baseline missing", "no backup yet",
                       "Source availability: Unavailable", "damaged", "files not audited"):
            # The JSON reader supplies its own parser error for damaged contents.
            if phrase == "damaged":
                phrase = "Invalid or unreadable metadata"
            self.assertIn(phrase, out)
        self.assertFalse(empty.repository_dir.exists())

        report = self.root / "selected report.txt"
        with patch("integrity_backup.service.scan", wraps=service.scan) as scan:
            code, out, err = self.call("profiles", "audit", "--ids", a.id, b.id, a.id, "--report", str(report))
        self.assertEqual((code, err), (0, ""))
        self.assertEqual([call.args[0] for call in scan.call_args_list], [alpha.source_dir, beta.source_dir])
        saved = report.read_text()
        self.assertIn(f"Approved-version snapshot: {older_a}", saved)
        self.assertIn(f"Approved-version snapshot: {older_b}", saved)
        self.assertEqual(saved.count("1 unique changed paths, added 0, deleted 0, content-modified 1, permission-changed 1"), 2)
        self.assertIn("Observation started:", saved)
        self.assertNotIn(f"[{offline.id}]", saved)
        self.assertEqual(contents(), before)

        mixed = self.root / "mixed report.txt"
        code, out, _ = self.invoke("profiles", "audit", "--ids", offline.id, a.id, "--report", str(mixed))
        self.assertEqual(code, 1)
        self.assertIn(f"{offline.name} [{offline.id}]: ERROR — not evaluated", mixed.read_text())
        self.assertIn(f"Approved-version snapshot: {older_a}", mixed.read_text())
        self.assertNotIn(f"{bad.name} [{bad.id}]", out)

        for entry, cfg, identity in ((a, alpha, older_a), (b, beta, older_b)):
            code, out, err = self.invoke("--profile", entry.id, "restore", identity, "notes.txt", "--output-dir", str(cfg.restore_dir))
            self.assertEqual((code, err), (0, ""))
            self.assertIn("Verified file restored", out)
            self.assertEqual((cfg.restore_dir / "notes.txt").read_text(), f"approved {entry.name}\n")
        self.assertEqual(self.invoke("--profile", a.id, "restore", older_a, "notes.txt", "--output-dir", str(beta.source_dir))[0], 1)
        self.assertEqual(contents(), before)

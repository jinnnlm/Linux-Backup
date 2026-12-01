"""Fresh, checked Linux presentation fixtures; deliberately retained as evidence."""
import os
from pathlib import Path
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile

PROJECT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))

from integrity_backup.config import load_config
from integrity_backup.errors import AppError
from integrity_backup.manifests import atomic_json
from integrity_backup.repository import Repository
from integrity_backup.service import audit, status


def main():
    if sys.platform != "linux" or not shutil.which("rsync"):
        raise AppError("Run in Linux with real rsync installed.")
    if os.geteuid() == 0:
        raise AppError("Run the demo as your logged-in Linux user without sudo.")
    # Resolve this new fixture because /var/tmp itself can be a symlink.
    evidence = Path(tempfile.mkdtemp(prefix="cit244-demo-", dir="/var/tmp")).resolve()
    os.environ["XDG_CONFIG_HOME"] = str(evidence / "settings")
    state_prefix = "XDG_CONFIG_HOME=" + shlex.quote(os.environ["XDG_CONFIG_HOME"]) + " "
    print(f"Demo evidence directory: {evidence}", flush=True)
    source = evidence / "source"
    (source / "nested/.lab").mkdir(parents=True)
    (source / "docs").mkdir()
    approved = b"LAB_MODE=safe\n"
    edited = source / "nested/.lab/settings.conf"
    edited.write_bytes(approved)
    edited.chmod(0o640)
    deleted = source / "docs/recovery plan.txt"
    deleted.write_bytes(b"Approved recovery plan\n")
    deleted.chmod(0o600)
    (source / "unchanged.txt").write_bytes(b"Stable lab reference\n")
    permissions = source / "permissions.txt"
    permissions.write_bytes(b"Same contents, new access mode\n")
    permissions.chmod(0o640)
    (source / "skip-link").symlink_to(edited)
    os.mkfifo(source / "skip-fifo")
    config_path = evidence / "config.json"
    config_data = {"source_dir": str(source), "repository_dir": str(evidence / "repository"),
                   "restore_dir": str(evidence / "menu-restored"),
                   "minimum_free_mib": 1, "overdue_hours": 26}
    atomic_json(config_path, config_data)
    config = load_config(config_path)
    entry = PROJECT / "file_audit_backup.py"
    # Use the same absolute interpreter for the demo, menu, and cron examples.
    python = Path(sys.executable).absolute()
    transcript = evidence / "terminal-transcript.txt"

    def run(*args, expected=0, using=config_path):
        command = [str(python), str(entry), "--config", str(using), *map(str, args)]
        display = state_prefix + shlex.join(command)
        print("\n$ " + display, flush=True)
        result = subprocess.run(command, text=True, capture_output=True, cwd=evidence)
        print(result.stdout, end="")
        if result.stderr:
            print(result.stderr, end="", file=sys.stderr)
        with transcript.open("a", encoding="utf-8") as stream:
            stream.write("$ " + display + "\n" + result.stdout + result.stderr + f"exit={result.returncode}\n")
        if result.returncode != expected:
            raise AppError(f"Expected exit {expected}, got {result.returncode}. Evidence retained at {evidence}")
        return result

    baseline = run("baseline")
    assert "4 regular files" in baseline.stdout and "Skipped items: 2" in baseline.stdout
    assert "No changes" in run("audit").stdout
    run("backup")
    first = Repository(config).snapshots()[0]
    baseline_bytes = Repository(config).baseline_path.read_bytes()
    initial = edited.stat()
    edited.write_bytes(b"LAB_MODE=risk\n")  # Same size and preserved mtime.
    os.utime(edited, ns=(initial.st_atime_ns, initial.st_mtime_ns))
    permissions.chmod(0o600)
    deleted.unlink()
    (source / "new notes.txt").write_bytes(b"Not approved yet\n")
    run("backup")
    second = Repository(config).snapshots()[0]
    assert first["id"] != second["id"]
    assert Repository(config).baseline_path.read_bytes() == baseline_bytes
    run("snapshots")
    report = evidence / "reports/audit.txt"
    printed = run("audit", "--report", report)
    assert report.read_text() in printed.stdout  # The terminal shows the same report.
    result = audit(config)
    changes = {c["path"]: c for c in result["changes"]}
    assert result["totals"] == {"added": 1, "deleted": 1, "content-modified": 1, "permission-changed": 1}
    assert changes["nested/.lab/settings.conf"]["snapshot_id"] == first["id"]
    assert changes["docs/recovery plan.txt"]["snapshot_id"] == first["id"]
    assert changes["new notes.txt"]["recovery"] == "No approved baseline version"
    assert changes["nested/.lab/settings.conf"]["categories"] == ["content-modified"]
    assert changes["permissions.txt"]["categories"] == ["permission-changed"]
    assert status(config)["latest"]["id"] == second["id"]
    old_data = Repository(config).snapshots_dir / first["id"] / "data"
    new_data = Repository(config).snapshots_dir / second["id"] / "data"
    old_unchanged = (old_data / "unchanged.txt").stat()
    new_unchanged = (new_data / "unchanged.txt").stat()
    assert (old_unchanged.st_dev, old_unchanged.st_ino) == (new_unchanged.st_dev, new_unchanged.st_ino)
    assert not (old_data / "skip-link").exists()
    assert not (new_data / "skip-fifo").exists()
    assert (new_data / "nested/.lab/settings.conf").read_bytes() == b"LAB_MODE=risk\n"
    assert stat.S_IMODE((old_data / "permissions.txt").stat().st_mode) == 0o640
    assert stat.S_IMODE((new_data / "permissions.txt").stat().st_mode) == 0o600
    script_output = evidence / "script-restored"
    run("restore", first["id"], "nested/.lab/settings.conf", "--output-dir", script_output)
    restored = script_output / "nested/.lab/settings.conf"
    assert restored.read_bytes() == approved
    assert stat.S_IMODE(restored.stat().st_mode) == 0o640
    assert restored.stat().st_ino != (old_data / "nested/.lab/settings.conf").stat().st_ino
    run("restore", first["id"], "docs/recovery plan.txt", "--output-dir", script_output)
    assert (script_output / "docs/recovery plan.txt").read_bytes() == b"Approved recovery plan\n"
    # A deterministic handled error: repeat the same export, expect no overwrite.
    repeated = run("restore", first["id"], "nested/.lab/settings.conf", "--output-dir", script_output, expected=1)
    assert "Output already exists" in repeated.stderr
    # A failed backup remains visible while the earlier recovery point still exists.
    failing_data = {**config_data, "minimum_free_mib": shutil.disk_usage(config.repository_dir).total / 1048576 + 1}
    failing_path = evidence / "config.failure.local.json"
    atomic_json(failing_path, failing_data)
    failed = run("backup", expected=1, using=failing_path)
    assert "Insufficient free space" in failed.stderr
    assert status(config)["attempt"]["outcome"] == "failed"
    assert [saved["id"] for saved in Repository(config).snapshots()] == [second["id"], first["id"]]
    run("status")
    menu_config = PROJECT / "demo/config.json"
    atomic_json(menu_config, config_data)
    menu = [str(python), str(entry), "--config", str(menu_config), "menu"]
    cron_log = evidence / "cron.log"
    cron_command = state_prefix + shlex.join([str(python), str(entry), "--config", str(config_path), "backup"])
    # Cron interprets percent signs even inside quotes. Its config stays pinned to
    # this fixture if a future demo updates the project-root menu config.
    cron_command = f"{cron_command} >> {shlex.quote(str(cron_log))} 2>&1".replace("%", "\\%")
    follow_up = "\n".join([
        f"Evidence: {evidence}", f"Project demo config: {menu_config}", f"Audit report: {report}", f"Transcript: {transcript}",
        f"Snapshot manifests: {Repository(config).snapshots_dir}/*/manifest.json",
        f"Approved snapshot: {first['id']}", f"Latest verified snapshot: {second['id']}",
        f"Restored check file: {restored}", f"Menu restore folder: {config.restore_dir}",
        "", "Open the numbered menu in Kali", state_prefix + shlex.join(menu),
        "Choose 2 to audit, 5 to restore nested/.lab/settings.conf from the approved snapshot, and 6 for status.",
        "", "Status command", state_prefix + shlex.join([str(python), str(entry), "--config", str(menu_config), "status"]),
        "", "Daily cron example at 18:00 in Kali", f"0 18 * * * {cron_command} # CIT244-DAILY",
        "", "Temporary cron test entry for manual addition with crontab -e",
        f"* * * * * {cron_command} # CIT244-TEST",
        "Wait across a minute boundary, then run:",
        "tail -n 20 " + shlex.quote(str(cron_log)),
        state_prefix + shlex.join([str(python), str(entry), "--config", str(config_path), "status"]),
        "crontab -l", "Remove ONLY the line ending # CIT244-TEST with crontab -e after collecting evidence.",
        "A scheduler-created third snapshot and a new success timestamp prove cron ran; this script does not edit cron.",
        "", "All demo assertions passed. Evidence is retained; no temporary fixture is auto-deleted.",
    ])
    (evidence / "NEXT-STEPS.txt").write_text(follow_up + "\n", encoding="utf-8")
    print("\n" + follow_up)


if __name__ == "__main__":
    try:
        main()
    except (AppError, OSError, AssertionError) as exc:
        print(f"Demo failed: {exc}", file=sys.stderr)
        raise SystemExit(1)

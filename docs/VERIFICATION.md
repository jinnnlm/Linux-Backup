# Finalization verification

November 30, 2026 · Asia/Manila

## Earlier results reported by the user

The user reported that the earlier Kali checkout passed 30 tests, completed the scripted demo, published a cron-triggered backup, and restored an approved file through the menu. Those results apply to the earlier checkout.

## Checks run during finalization

| Check | Result |
| --- | --- |
| `python -m unittest discover -s tests -v` on Windows | 8 passed. 31 tests requiring Linux or real rsync were skipped. |
| `python3 -m unittest discover -s tests -v` on Ubuntu WSL2 with `CIT244_TEST_INSTALLED` set | 39 passed, zero skips. Ran as `jinll` (UID 1000) with Python 3.12.3 and real `/usr/bin/rsync`. |
| Fresh local `pipx install` | pipx 1.8.0 installed Linux Backup 1.0.0 from a Linux-filesystem copy of this checkout. The test used a temporary pipx home and bin directory under `/var/tmp/cit244-pipx-1PjQH0`. |
| Installed workflow from an unrelated directory | `--help`, `setup`, default menu, explicit-config menu, baseline, both verified backups, snapshots, audit report, restore and status passed. The restored text and mode `640` matched approval. |
| Isolated launcher | The helper generated the `Linux Backup` entry in a temporary XDG data directory. The quoted `Exec` and absolute `TryExec` matched the installed executable path, which contained spaces. The suite checked that regeneration changed only the managed entry. |
| `bash scripts/demo.sh` in WSL | Passed real full and incremental snapshots, four audit categories, skipped entries, restore with mode check, overwrite refusal, and low-space failure. The failed copy did not add a snapshot. |
| Checkout commands with `--config demo/config.json` in a separate WSL invocation | Audit, snapshots, status, and the numbered menu all ran successfully after the demo exited. |
| Unattended installed backup | Invoked separately with explicit absolute paths, cwd `/`, closed stdin, minimal environment, and redirected output. It published a verified snapshot and logged its ID. |
| Local deliverable checks | Documentation links and anchors, console entry metadata, author names, and LF shell line endings passed. |

The Linux suite exercises actual file permissions and hard links and tests simulated rsync, disk-full, and interruption outcomes. `CIT244_TEST_INSTALLED` is optional for ordinary source-only runs. Without it, the installed-entry test is skipped. The [design traceability table](DESIGN.md#requirement-traceability) maps the requirements to implementation and verification.

The final WSL demo fixture is `/var/tmp/cit244-demo-byo09d_9`. It contains `NEXT-STEPS.txt`, `terminal-transcript.txt`, `reports/audit.txt`, snapshot manifests and attempt records, and `script-restored/nested/.lab/settings.conf`. The approved snapshot is `20261130T131712141962Z-0e93e57f`, and the latest verified snapshot is `20261130T131712315366Z-b2f37d78`. Run the demo in Kali to create a fresh config and evidence on that VM.

## Checks remaining for the final Kali submission

VMware reported zero running guests during finalization. The launcher file was generated and inspected, and the unattended invocation was checked directly. Opening the entry from Kali's desktop and proving a real scheduler-triggered run of the finalized version require the live VM and a user crontab. Follow the [Kali evidence and cron steps](DEMO.md).

From the fresh Kali copy, run:

```bash
python3 -m unittest discover -s tests -v
bash scripts/demo.sh
python3 file_audit_backup.py --config demo/config.json menu
pipx install .
linux-backup --help
linux-backup setup
python3 scripts/install_launcher.py
```

Then open **Linux Backup** from the desktop menu. For scheduling, enable `cron`, add the temporary absolute-path test entry with `crontab -e`, collect the new snapshot ID and redirected output, and remove only `# CIT244-TEST`. [Cron verification commands](../README.md#schedule-backups-and-verify-cron)

The workspace has no Git repository or verified remote. GitHub owner, repository name, and visibility are pending. A published fresh-clone installation remains to be checked after the team confirms the proposed MIT choice and pushes the project. [Publication steps](../README.md#maintainer-publication-steps)

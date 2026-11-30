# Linux Backup

**Linux File Integrity, Backup, and Recovery Utility** is a CIT 244 terminal application for Kali Linux. It monitors one source directory, creates verified backups in one local repository, and restores individual files into a separate folder. The numbered menu and scriptable commands use the same operations.

**Course:** CIT 244 / BSIT-4A  
**Submission date:** December 04, 2026  
**Authors:** Jim Lloyd Mondragon, Shiela Mae Nonescan, Allysseus Durban, and Keana Rose Andoque  
**Contact:** jimlloyd.mondragon@wvsu.edu.ph

| Term | Meaning |
| --- | --- |
| Baseline | A reference you approve. It records the SHA-256 digest, ordinary access permissions, and size of each regular file in the source. |
| Verified snapshot | A dated backup whose file list, digests, sizes, and access modes were checked before publication. Restore checks the selected file again. |
| Approved-version lookup | For a changed or deleted file, audit looks for the newest snapshot with the path, bytes, and mode recorded in the baseline. A later backup may contain edited bytes. |
| Incremental storage | The first backup copies every regular file. Later snapshots can share the on-disk copy of an unchanged file through a hard link. Each snapshot still has its own complete file tree. |

## Install from GitHub on Kali Linux

Use Python 3.10 or newer and a normal Kali account inside VMware. You need internet access for the initial package install, Git clone, and pipx build. Your account needs read access to source files, read/search access to source directories, and write/search access to the repository and restore destinations or their nearest existing parent. Use a Linux filesystem that supports file modes and hard links. The app uses Python's standard library and external `rsync`. `pipx` sets up the command and `cron` runs it on a schedule.

```bash
sudo apt update
sudo apt install git python3 python3-venv rsync cron pipx
```

Clone the [Linux Backup repository](https://github.com/jinnnlm/Linux-Backup) and install from the clone.

```bash
git clone https://github.com/jinnnlm/Linux-Backup.git
cd Linux-Backup
pipx ensurepath
pipx install .
linux-backup --help
```

If `linux-backup` is absent from PATH, open a new terminal. To use it immediately, run the full executable path. pipx normally exposes commands in `~/.local/bin` and honors `PIPX_BIN_DIR`. [pipx command reference](https://pipx.pypa.io/latest/docs/)

```bash
"${PIPX_BIN_DIR:-$HOME/.local/bin}/linux-backup" --help
```

Run all application commands, pipx commands, tests, and `crontab -e` as your normal user. Use `sudo` for installing system packages and enabling the cron service.

## One-time setup

Use these commands for a fresh practice setup. If these directories contain a previous practice run, use fresh directories or continue that run from its existing baseline.

```bash
mkdir -p "$HOME/Documents/BackupPractice" \
  "$HOME/Backups/BackupPractice" \
  "$HOME/Recovered/BackupPractice"
printf 'My original content\n' > "$HOME/Documents/BackupPractice/example.txt"
linux-backup setup
```

Enter one answer at a time and press **Enter** after each response. Type the path shown in the table, including `~`. Linux Backup expands it to your home directory.

| Setup prompt | What to enter | Purpose |
| --- | --- | --- |
| Existing source directory | `~/Documents/BackupPractice` | Folder containing the working `example.txt`. |
| Separate backup repository | `~/Backups/BackupPractice` | Location for the baseline, snapshots, and attempt history. |
| Separate restore output folder | `~/Recovered/BackupPractice` | Default destination for independent recovered copies. |
| Minimum free space (MiB) `[100]` | Press Enter to use **100 MiB** | Refuse a backup if less space is available and warn about low space in status. |
| Overdue after (hours) `[26]` | Press Enter to use **26 hours** | Mark backup status overdue when the latest verified snapshot is older than this. |

By default, setup saves to `~/.config/linux-backup/config.json`. An absolute `XDG_CONFIG_HOME` places it at `$XDG_CONFIG_HOME/linux-backup/config.json`. Setup validates the answers and saves absolute directory paths. If a config already exists, type `yes` at the replacement prompt to proceed. Any other answer cancels setup. To keep your regular config and try the example separately, run `linux-backup --config "$HOME/backup-practice-config.json" setup`, then pass the same `--config` before every subcommand in the walkthrough.

### Everyday launch

After setup, run `linux-backup` from any directory to open the numbered menu. An interactive launch with a missing config offers setup. An unattended command reports the missing file and how to create it.

```bash
cd "$HOME"
linux-backup
```

Use `--config` before the subcommand to select a different configuration. For example, after `bash scripts/demo.sh` generates `demo/config.json`, run this from the checkout directory. Use the absolute path to that file when launching from elsewhere.

```bash
linux-backup --config demo/config.json menu
```

### Add Linux Backup to the desktop applications menu

From the Git clone, run the helper and open **Linux Backup** from the Kali application menu. The helper installs `linux-backup.desktop` under `${XDG_DATA_HOME:-$HOME/.local/share}/applications`. It records the absolute installed command and opens it in a terminal. Running the helper again updates this launcher. You can pass an explicit installed executable if PATH has yet to refresh or if you use a custom pipx directory.

```bash
python3 scripts/install_launcher.py
# Equivalent with an explicit executable path
python3 scripts/install_launcher.py "${PIPX_BIN_DIR:-$HOME/.local/bin}/linux-backup"
```

## Numbered menu controls

| Number | Label | Purpose | Required inputs |
| --- | --- | --- | --- |
| 1 | Create Baseline | Approve the current source files and access modes. | None for a new baseline. Type `yes` to replace an existing one. |
| 2 | Run Audit | Show changes from the baseline and the snapshot ID that matches each recoverable approved version. | None. A baseline must exist. |
| 3 | Run Backup | Create and verify a snapshot from the current source. | None. `rsync` and sufficient free space are required. |
| 4 | List Snapshots | Show completed snapshot IDs and UTC timestamps. | None. |
| 5 | Restore File | Verify a file in the selected snapshot and save an independent copy. | Snapshot ID, file path relative to the source, destination, and `yes` to confirm. Press Enter for the configured destination. |
| 6 | Backup Status | Show baseline state, free space, latest verified backup, backup age, and latest attempt. | None. |
| 7 | Exit | Close the menu. | None. |

For `BackupPractice/example.txt`, enter `example.txt` as the relative file path. A nested file would use a path such as `notes/example.txt`. Copy the full snapshot ID from the audit recommendation or the snapshot list. For a restore, review the displayed ID, file, and destination before typing `yes`. Pressing Enter at the destination prompt selects `~/Recovered/BackupPractice` for the sample setup. An existing baseline is separate from your backups. Replace it only when you intend to approve the current source as the new reference.

For a first menu run, choose **1** to approve `example.txt`, **3** to create its first snapshot, **2** to see `No changes`, then **6** to check status. The menu returns after each action. Invalid numbers or text print an error and prompt again. An expected operation error appears on stderr and returns you to the menu. EOF closes the menu with exit `0`. Ctrl+C stops the application with exit `130`.

## First backup, audit, and restore

Use the practice configuration created above. If you already chose options **1** and **3** in the menu, go straight to the edit step. Otherwise, approve `example.txt` while it contains `My original content`, then make the first snapshot.

```bash
linux-backup baseline
linux-backup backup
```

Edit the working file, save a second snapshot, and audit against the original baseline.

```bash
printf 'My edited content\n' > "$HOME/Documents/BackupPractice/example.txt"
linux-backup backup
linux-backup audit --report "$HOME/Recovered/BackupPractice/audit.txt"
linux-backup snapshots
```

The audit marks `example.txt` as `content-modified`. Its **Approved-version snapshot** is the older snapshot containing `My original content`. The **Latest verified backup** is the newer snapshot containing `My edited content`. Replace **`SNAPSHOT_ID`** in the restore command with the full ID shown beside **Approved-version snapshot** for `example.txt`.

```bash
linux-backup restore SNAPSHOT_ID example.txt --output-dir "$HOME/Recovered/BackupPractice"
cat "$HOME/Recovered/BackupPractice/example.txt"
linux-backup status
```

`cat` prints `My original content`. Restore produces an independent copy at `~/Recovered/BackupPractice/example.txt` with the approved access mode. A restore to an existing file gives an error. To repeat the exercise with the menu, choose **5** and enter a new destination folder.

## Command and configuration reference

Place `--config PATH` before the subcommand. The default is `linux-backup/config.json` under `${XDG_CONFIG_HOME:-$HOME/.config}`. Environment values and `~` are expanded for the default XDG path. A relative XDG location falls back to `~/.config`. An explicit config takes precedence, and its relative path is interpreted from the current directory. No config is needed for `--help` or any subcommand's `--help`.

| Command | Action and options |
| --- | --- |
| `linux-backup` or `linux-backup menu` | Open the numbered menu. |
| `linux-backup --help` or `linux-backup restore --help` | Show overall or per-command help. |
| `linux-backup setup` | Prompt for source, repository, restore path and thresholds. Requires confirmation to replace an existing config. |
| `linux-backup baseline [--replace]` | Approve the live files. Use `--replace` only after reviewing the source and deciding to change approval. |
| `linux-backup audit [--report REPORT_PATH]` | Compare to approval and find available recovery versions. Optionally save the displayed text outside the source and repository. |
| `linux-backup backup` | Create one verified full or incremental snapshot. |
| `linux-backup snapshots` | List completed snapshots with IDs, UTC dates and file counts. |
| `linux-backup restore SNAPSHOT_ID RELATIVE_FILE --output-dir DIRECTORY` | Export one relative file path from a completed snapshot. The output directory is required for the command. Quote paths containing spaces. |
| `linux-backup status` | Check baseline presence, free space, latest verified snapshot, overdue status and latest recorded attempt. This reads metadata without rehashing file contents. |

For development or scripted coursework, `python3 file_audit_backup.py` from the project root accepts the same commands, options and config default. To keep a checkout-local config, pass it explicitly, for example `python3 file_audit_backup.py --config config.json menu`. The demo always uses `--config demo/config.json` when invoked from the project root.

To configure by hand, copy `config.example.json` to the default location or to a path passed with `--config`. Use three separate directories. The paths in the shipped example are relative to the location where you save it.

| JSON field | Value |
| --- | --- |
| `source_dir` | Required. Existing readable and searchable directory. |
| `repository_dir` | Required. Separate local repository associated with that source's canonical path. Created on first write. Start with an empty destination for a new source. |
| `restore_dir` | Optional for existing configs. Setup asks for it, and the menu uses it when you press Enter at the destination prompt. |
| `minimum_free_mib` | Nonnegative number, default `100`. Free-space floor before copying and warning threshold in status. One MiB is 1,048,576 bytes. |
| `overdue_hours` | Positive number, default `26`. A backup older than this threshold, or no backup, is overdue. |

Directory values expand `~` and resolve relative to the **config file**, including under cron. The source, repository, and restore directory must be disjoint. Their paths may not go through symbolic links. Relative `--report` and `--output-dir` values use the **terminal's working directory**. Numeric settings must be finite JSON numbers at most `1e12`. The scanner includes hidden and nested regular files and reports symbolic links and special files as skipped. It reports an unreadable source file as an error. A file can count as both content-modified and permission-changed. Added files have no approved version. Backups preserve baseline approval.

| Exit | Meaning |
| --- | --- |
| `0` | Operation complete, including audits with changes, menu exit or EOF, and setup declined explicitly. |
| `1` | Operational or config error, or setup ended before input was complete. Read stderr for the cause. |
| `2` | Invalid syntax. See `--help` or subcommand help. |
| `3` | Another process holds the repository writer lock. Retry later. |
| `130` | Interrupted with Ctrl+C. |

## Schedule backups and verify cron

Kali must be running when the job is due. A normal user crontab uses Kali's local timezone and skips missed runs while the VM is off. Snapshot and attempt times are ISO 8601 UTC (`+00:00`), and dated snapshot IDs use `Z` for UTC. Use the absolute installed command and an explicit normal config so a scheduled job does not depend on shell startup files. Make the log directory first.

```bash
sudo systemctl enable --now cron
systemctl is-active cron
command -v linux-backup
mkdir -p "$HOME/.local/state/linux-backup"
crontab -e
```

Use your actual absolute paths in these examples. The daily job runs at 18:00. The test example runs every minute and writes to a separate log. Quote paths containing spaces and write literal percent signs as `\%` in crontab commands.

```cron
0 18 * * * /home/student/.local/bin/linux-backup --config /home/student/.config/linux-backup/config.json backup >> /home/student/.local/state/linux-backup/cron.log 2>&1 # CIT244-DAILY
```

```cron
* * * * * /home/student/.local/bin/linux-backup --config /home/student/.config/linux-backup/config.json backup >> /home/student/.local/state/linux-backup/cron-test.log 2>&1 # CIT244-TEST
```

For the test, record the time and snapshot list, add only the test line, then wait across a minute boundary while leaving manual backup idle. In the commands below, set `config` to the same absolute config used in the entry.

```bash
config="$HOME/.config/linux-backup/config.json"
date --iso-8601=seconds
crontab -l
tail -n 20 "$HOME/.local/state/linux-backup/cron-test.log"
linux-backup --config "$config" snapshots
linux-backup --config "$config" status
journalctl -u cron --since '5 minutes ago' --no-pager
```

A genuine run leaves `Verified backup published` in the redirected output and a matching snapshot ID and UTC timestamp in the observed window. The journal can corroborate which job ran if readable. Remove only the line ending `# CIT244-TEST` with `crontab -e` and check `crontab -l` again. The script also prints absolute cron examples for its isolated fixture. [Demonstration and evidence](docs/DEMO.md)

## Troubleshooting and retention

| Symptom | What to do |
| --- | --- |
| `linux-backup: command not found` | Check `pipx list`, run `pipx ensurepath`, and open a new terminal. Use `"${PIPX_BIN_DIR:-$HOME/.local/bin}/linux-backup"` if PATH has yet to refresh. |
| `rsync is missing` | Install it in Kali with `sudo apt install rsync`. |
| Missing or invalid config | Run `linux-backup setup` or check your explicit JSON path and values. Confirm intentionally before replacing a config. |
| Missing or damaged baseline | Create a baseline only after reviewing the source. For damaged metadata, recover a known-good copy or deliberately use `baseline --replace` after reviewing the approved files. |
| Permission denied during scan or restore | Check file read and directory search/write permissions as the logged-in user. For VMware testing, copy to Kali's Linux filesystem first. |
| No matching approved version | Use another known-good backup if available. A newly added file has no prior approval. A newer backup can contain an edit. |
| Insufficient space or actual disk-full error | Check the target and free space. Free space or use separate storage. `status` still shows the latest verified snapshot if the repository is readable. Check stderr or the cron log if the attempt could not be written. |
| Repository busy | Wait for the other writer and retry. Leave `.lock` in place. |
| Restore output already exists | Use a new output directory or move the existing file after reviewing it. |
| Snapshot manifest or restore verification fails | Keep the damaged snapshot for inspection and restore from another known-good snapshot. If backup verification failed due to a changing source, quiet it and retry. |
| No scheduled backup | Check that Kali stayed on, cron is active, the entry belongs to your user, absolute paths are correct, and the log directory is writable. Inspect the redirected log and journal. |

Keep the source quiet during a backup. If files change during copying, verification may fail and the run can be retried. The free-space floor is a threshold, and the disk can still fill during a copy. Retention is manual. Pause scheduled jobs and make sure no operation is using the repository before removing a deliberately selected whole snapshot directory or abandoned `.staging-*` directory. Preserve individual files and modes inside snapshots because files may share inodes. Same-disk backup is sufficient for mistakes in class. Recovery from failure of the source disk requires a separate storage device.

## Update and uninstall

From the Git clone, confirm `git status --short` is clean and verify `origin` points to GitHub. Pull the update, run the tests and demo on the updated source, then rebuild the installed app from that checkout. Confirm `pipx list` identifies the intended `linux-backup` installation before replacing it.

```bash
git pull --ff-only
python3 -m unittest discover -s tests -v
bash scripts/demo.sh
pipx install --force .
linux-backup --help
```

If the executable location changes, rerun the launcher helper and update any cron entries that use that path. For removal, edit `crontab -e` to remove only this app's scheduled jobs, then run:

```bash
pipx uninstall linux-backup
rm -f -- "${XDG_DATA_HOME:-$HOME/.local/share}/applications/linux-backup.desktop"
```

The uninstall removes the installed program and the second command removes its menu launcher. Config, source, snapshots, and restored files live separately and remain available.

## Development and VMware source transfer

On Windows, save your edits in `C:\Users\jinll\Desktop\CIT244-Linux-Backup`, or pull upstream changes into that checkout. The VMware share `/mnt/hgfs/CIT244-Linux-Backup` shows those Windows files. To update a separate Kali test copy, copy the updated source across the share using the steps below. When that copy passes verification, run `pipx install --force .` from it to update the installed command.

In VMware **VM Settings → Options → Shared Folders**, share the Windows folder using the name `CIT244-Linux-Backup`. If the share is missing in Kali, install `open-vm-tools` and `open-vm-tools-desktop` if needed. Kali's additional VMware scripts, available through `kali-tweaks` → **Virtualization**, include the administrative mount helper `/usr/local/sbin/mount-shared-folders`. You can also mount just this share in your home directory with the VMware FUSE client. [Kali guest tools](https://www.kali.org/docs/virtualization/install-vmware-guest-tools/) · [VMware shared folders](https://knowledge.broadcom.com/external/article?legacyId=60262)

```bash
ls /mnt/hgfs/CIT244-Linux-Backup
# If the shared folder is absent, use the guest FUSE client as your account
mkdir -p "$HOME/vmware-cit244-share"
vmhgfs-fuse .host:/CIT244-Linux-Backup "$HOME/vmware-cit244-share"
```

Create a fresh test copy on Kali's own filesystem to preserve the earlier working copy and evidence. Set `project_share` to `$HOME/vmware-cit244-share` if you used the alternate mount.

```bash
project_share=/mnt/hgfs/CIT244-Linux-Backup
mkdir -p "$HOME/Projects"
kali_test=$(mktemp -d "$HOME/Projects/CIT244-Linux-Backup-final.XXXXXX")
rsync -rt --exclude='.git/' --exclude='.venv/' --exclude='__pycache__/' \
  --exclude='demo/' --exclude='demo-data/' --exclude='config.json' \
  --exclude='backups/' --exclude='repository/' --exclude='reports/' \
  --exclude='evidence/' --exclude='screenshots/' --exclude='*.log' \
  --exclude='build/' --exclude='dist/' --exclude='*.egg-info/' \
  "$project_share/" "$kali_test/"
cd "$kali_test"
python3 file_audit_backup.py --help
python3 -m unittest discover -s tests -v
bash scripts/demo.sh
python3 file_audit_backup.py --config demo/config.json menu
```

The suite uses real rsync and temporary files on Linux. Run it as a regular user for the permission checks. When testing a fresh pipx executable, set `CIT244_TEST_INSTALLED` to its absolute path to include the installed-entry test. The demo prints the menu command, the report and snapshot paths, the recovered file, and cron examples.

### Maintainer publication steps

This checkout uses branch `main` and remote `origin` at `https://github.com/jinnnlm/Linux-Backup.git`. Verify both before committing. Review the diffs and stage the intended source and documentation.

```bash
git status --short
git branch --show-current
git remote -v
git diff --check
git diff --stat
git diff
git add -- .gitignore .gitattributes LICENSE README.md pyproject.toml config.example.json file_audit_backup.py integrity_backup scripts tests docs
git diff --cached --check
git diff --cached
git commit -m "Improve Linux Backup setup guide and fix demo paths"
```

Keep local configs, backups, demo evidence, archives, logs, and caches out of the commit. Review what will go to `origin/main`, then push from the reviewed branch.

```bash
git remote get-url origin
git fetch origin
git log --oneline origin/main..main
git push origin main
```

After pushing the reviewed revision, verify `pipx install .` and `linux-backup --help` from a fresh GitHub clone. The [proposal](docs/PROPOSAL.md), [design and requirement mapping](docs/DESIGN.md), [demo](docs/DEMO.md), and [verification record](docs/VERIFICATION.md) accompany the project.

## Source-file map

| File | Responsibility |
| --- | --- |
| [file_audit_backup.py](file_audit_backup.py) | Checkout entry point. Calls the same CLI as the installed command. |
| [cli.py](integrity_backup/cli.py) | Command parsing, numbered menu, shared dispatch, and exit codes. |
| [config.py](integrity_backup/config.py), [config.example.json](config.example.json) | Interactive setup, defaults, directory and threshold validation, and an example config. |
| [service.py](integrity_backup/service.py) | Baselines, audits, approved-version lookup, rsync staging and verification, restore, and status. |
| [scanner.py](integrity_backup/scanner.py) | Streaming SHA-256 and file metadata capture for baselines and verification. |
| [repository.py](integrity_backup/repository.py) | Repository identity, writer lock, snapshot lookup, and attempt history. |
| [manifests.py](integrity_backup/manifests.py) | JSON schemas, validation, timestamps, and atomic metadata writes. |
| [paths.py](integrity_backup/paths.py) | Containment, IDs, symlink rejection, and safe directory traversal. |
| [presentation.py](integrity_backup/presentation.py) | Terminal summaries and saved audit reports. |
| [demo.sh](scripts/demo.sh), [demo_workflow.py](scripts/demo_workflow.py) | Repeatable demo fixtures, assertions, and evidence output. |
| [install_launcher.py](scripts/install_launcher.py) | Kali desktop menu launcher for the installed executable. |
| [test_cli.py](tests/test_cli.py), [test_core.py](tests/test_core.py) | CLI, menu, setup, launcher, and backup/restore regression tests. |
| [pyproject.toml](pyproject.toml) | Package metadata and the `linux-backup` console entry point. |

## License and support

Linux Backup is MIT-licensed. The 2026 copyright holders are Jim Lloyd Mondragon, Shiela Mae Nonescan, Allysseus Durban, and Keana Rose Andoque. Contact jimlloyd.mondragon@wvsu.edu.ph or report a problem through GitHub. [MIT License](LICENSE) · [GitHub Issues](https://github.com/jinnnlm/Linux-Backup/issues)

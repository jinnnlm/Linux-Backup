# Linux Backup

**Linux File Integrity, Backup, and Recovery Utility** is a CIT 244 terminal application for Kali Linux. A Backup Profile protects one existing source folder. Create several profiles to audit, back up, and recover files from different locations. Each profile maintains its own approval, local repository, and restore destination.

**Course:** CIT 244 / BSIT-4A  
**Submission date:** December 04, 2026  
**Authors:** Jim Lloyd Mondragon, Shiela Mae Nonescan, Allysseus Durban, and Keana Rose Andoque  
**Contact:** jimlloyd.mondragon@wvsu.edu.ph

| Term | Meaning |
| --- | --- |
| Backup Profile | Saved settings for one source folder, including its repository, restore destination, and backup health thresholds. |
| Source folder | An existing working directory. Edit your original files here. |
| Backup repository | Application-managed storage for snapshots, the baseline, and backup attempts. Files copied into it by hand do not become snapshots. |
| Restore destination | Folder for independent copies exported during recovery. |
| Baseline | A reference you approve. It records each regular file's SHA-256 digest, access permissions, and size. A baseline alone does not store recoverable files. |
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

Run `linux-backup` or `linux-backup menu` to open **Select Backup Profile**. Choose **A — Add Backup Profile**, enter a display name such as `Thesis Draft`, and enter the path of an existing folder. Your originals stay there. Repeat for each folder you want to protect. For example, you could register `~/Documents/Research`, `~/Pictures`, `~/Projects/Thesis`, `~/Desktop/Client Work`, and `~/Music` if they exist and do not overlap.

```bash
linux-backup
```

Press Enter after each answer. You choose the display name, and Linux Backup automatically generates a stable profile ID. For a new profile named `Thesis Draft`, the wizard suggests these paths. `PROFILE_ID` stands for the ID shown by the wizard.

| Setting | Suggested path |
| --- | --- |
| Backup repository | `~/Backups/LinuxBackup/Thesis-Draft-PROFILE_ID` |
| Restore destination | `~/Recovered/LinuxBackup/Thesis-Draft-PROFILE_ID` |

New defaults use `<readable-name>-<stable-id>`. The prefix keeps ASCII letters and digits, converts spaces and punctuation to hyphens, and uses `Profile` if normalization leaves no usable characters. The suffix is the full stable ID used by commands and cron. Existing Backup Profiles retain their stored paths, including ID-only folders, imported settings, and custom destinations. Choose **8 — View Profile Details** to check the actual paths.

Press Enter to accept the shown paths, **100 MiB** minimum free space, and **26 hours** before a backup is overdue. Choose **C** to customize the directories or thresholds, or **Q** to cancel. At the final review, verify the full paths and type `yes` to save. Any other answer cancels. You can use `~`, absolute paths, or paths relative to the directory where you ran the wizard. The app creates storage directories as needed.

Saving a Backup Profile only saves settings. **Create Baseline** approves the current file state. **Run Backup** creates a verified snapshot. Protect distinct, readable directories and keep the storage directories separate from all registered sources and other profiles' storage. Names that differ only by case, spacing, or Unicode normalization count as duplicates.

### Everyday launch

Run `linux-backup` from any directory, then type a profile number to open its actions. The action menu shows the name and full source path. Use **9 — Switch Profile** to return to the selector. If you already have a valid legacy default configuration, the selector registers it once as **Default** (`default`) unless its source is already registered. Linux Backup uses the same baseline, snapshots, and history. An invalid legacy config produces a warning and you can still add a Backup Profile.

```bash
cd "$HOME"
linux-backup
```

Use `linux-backup profiles` to find stable IDs. `--profile PROFILE_ID menu` opens that Backup Profile directly. `--config PATH menu` opens the action menu for an explicit configuration. After `bash scripts/demo.sh` generates `demo/config.json`, run the second command from the checkout, or pass the absolute path from elsewhere.

```bash
linux-backup --profile PROFILE_ID menu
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

At **Select Backup Profile**, choose a listed number or use an action letter.

| Choice | Action |
| --- | --- |
| Number | Open the Backup Profile shown on that line. |
| A | Add Backup Profile. |
| S | View All Profiles Status. |
| U | Audit Selected Profiles. |
| M | Manage a registered profile, including when its source is offline. |
| Q | Exit. |

| Number | Label | Purpose | Required inputs |
| --- | --- | --- | --- |
| 1 | Create Baseline | Approve the current source files and access modes. | None for a new baseline. Type `yes` to replace an existing one. |
| 2 | Run Audit | Show changes from the baseline and the snapshot ID that matches each recoverable approved version. | None. A baseline must exist. |
| 3 | Run Backup | Create and verify a snapshot from the current source. | None. `rsync` and sufficient free space are required. |
| 4 | List Snapshots | Show completed snapshot IDs and UTC timestamps. | None. |
| 5 | Restore File | Verify a file in the selected snapshot and save an independent copy. | Snapshot ID, file path relative to the source, destination, and `yes` to confirm. Press Enter for the configured destination. |
| 6 | Backup Status | Show baseline state, free space, latest verified backup, backup age, and latest attempt. | None. |
| 7 | Exit | Close Linux Backup. | None. |
| 8 | View Profile Details | Show the stable ID, directories, thresholds, and explicit backup command. | None. |
| 9 | Switch Profile | Return to the selector. | None. |
| 10 | Manage Profile | Rename the display label, move the backup repository, or change the restore destination. | Select a registered profile. Review and confirm changes. |

For a file directly inside the source, enter a name such as `example.txt`. A nested file uses a path such as `notes/example.txt`. Copy the full snapshot ID from the audit recommendation or snapshot list. For a restore, review the displayed ID, file, and destination before typing `yes`. Pressing Enter at the destination prompt uses the configured restore directory. An existing baseline is separate from your backups. Replace it only when you intend to approve the current source as the new reference.

For a first menu run, choose **1** to approve the source, **3** to create its first snapshot, **2** to audit, then **6** to check status. Each action returns to the menu. An invalid choice such as `abc` prompts again. A recoverable operation error appears on stderr and returns you to the menu. EOF closes the menu with exit `0`. Ctrl+C stops the application with exit `130`.

## First backup, audit, and restore

For a disposable exercise, create a small working folder and register it as a Backup Profile using **A**. Note the profile ID printed after saving. This example edits only the practice file.

```bash
practice=$(mktemp -d "$HOME/BackupPractice.XXXXXX")
printf 'My original content\n' > "$practice/example.txt"
printf '%s\n' "$practice"
linux-backup
```

Replace `PROFILE_ID` with the saved ID. If you already chose options **1** and **3**, proceed to the edit step.

```bash
profile=PROFILE_ID
linux-backup --profile "$profile" baseline
linux-backup --profile "$profile" backup
```

Edit the working file, save a second snapshot, and audit against the original baseline.

```bash
printf 'My edited content\n' > "$practice/example.txt"
linux-backup --profile "$profile" backup
linux-backup --profile "$profile" audit
linux-backup --profile "$profile" snapshots
```

The audit marks `example.txt` as `content-modified`. Its **Approved-version snapshot** is the older snapshot containing `My original content`. The **Latest verified backup** is the newer snapshot containing `My edited content`. Replace **`SNAPSHOT_ID`** in the restore command with the full ID shown beside **Approved-version snapshot** for `example.txt`.

```bash
output=$(mktemp -d "$HOME/BackupPracticeRecovered.XXXXXX")
linux-backup --profile "$profile" restore SNAPSHOT_ID example.txt --output-dir "$output"
cat "$output/example.txt"
linux-backup --profile "$profile" status
```

`cat` prints `My original content`. The restored file is independent of the snapshot and your working copy. A restore to an existing file gives an error. Editing the original does not create a snapshot until a manual or scheduled backup runs. New working files appear as added in audits until you deliberately approve a new baseline.

## Review multiple Backup Profiles

**S — View All Profiles Status** reads configuration and repository metadata. It shows source availability, baseline, latest verified backup, age, and latest attempt for each profile. An older successful backup can remain available after a later failed attempt. Status does not establish whether source files changed. An unavailable result indicates an error or missing information.

**U — Audit Selected Profiles** accepts numbers such as `1,3,5` or `All`. Blank input or `Q` cancels. Invalid choices are rejected as a whole and duplicate choices are checked once. Review the selected names and sources, then press Enter to audit without a report, type a report path, or enter `Q` to cancel. Each source is audited in sequence with observation timestamps and a separate summary. A failed audit reports **not evaluated** and leaves other selected results available. The distinct changed-path total counts a file once even when both its content and permissions changed. Ctrl+C marks unfinished profiles incomplete and exits with `130`.

The equivalent commands never prompt. Replace the example IDs with IDs from `linux-backup profiles`.

```bash
linux-backup profiles status
linux-backup profiles audit --ids PROFILE_ID_A PROFILE_ID_B
linux-backup profiles audit --all
linux-backup profiles audit --ids PROFILE_ID_A PROFILE_ID_B --report "$HOME/selected-audit.txt"
```

Use exactly one of `--ids` or `--all`. An explicit audit of an empty catalog fails. Use a new report filename outside all registered sources, repositories, restore destinations, and application settings. Linux Backup checks the destination before scanning and again before saving. It refuses symlink paths, existing files, or a destination it cannot verify against the catalog. A missing source can still appear as an error in a combined report when its registered paths can be checked. A corrupt config can prevent that report from being saved. Completed audits with profile errors can produce a report and exit nonzero. An interrupted audit leaves its partial results on the terminal.

## Manage Profile

Open **10 Manage Profile** from a registered profile, or choose **M** at the selector and pick a listed profile. The submenu shows the stable ID, source, and saved paths. Choose **1** to rename the display label, **2** to change the backup repository, **3** to change the restore destination, or **4** to go back. An independent `--config` menu requires switching to a registered profile for management.

A label change keeps the stable ID and all directories. A storage change affects one profile and one directory per operation. The source stays in place. For an existing directory, a same-filesystem rename preserves its inode, permissions, and hard links. Use a new, complete profile directory with an existing writable parent. Even an empty folder or dangling link at the new location is refused. A missing or uninitialized repository must be reconnected or repaired first. If the restore folder has never been created, you can change its saved destination without moving any files.

```bash
linux-backup profiles rename PROFILE_ID "New Display Name"
linux-backup profiles move-storage PROFILE_ID --backup-dir /new/parent/Profile-ID --dry-run
linux-backup profiles move-storage PROFILE_ID --backup-dir /new/parent/Profile-ID --yes
linux-backup profiles move-storage PROFILE_ID --restore-dir /new/parent/Profile-ID --dry-run
linux-backup profiles move-storage PROFILE_ID --restore-dir /new/parent/Profile-ID --yes
```

Use one destination flag and one approval mode. Without `--yes` or `--dry-run`, a terminal prompts for `yes` after the preview. Other responses cancel. An unattended command requires an explicit approval mode. The command succeeds without change if the canonical destination already matches the saved path. If a backup or relocation is active, a conflicting command may exit `3`. Retry once it finishes. A failed move exits `1`, a syntax error exits `2`, and Ctrl+C exits `130`.

Before relocating, update every installed or direct command and every scheduled job that shares the application state. Close older sessions and make sure participating commands use the same `XDG_CONFIG_HOME` or the same per-user default. The app coordinates those commands. External filesystem edits and older versions are outside that coordination. Linux and the storage filesystem must support no-overwrite `renameat2`.

The move updates the selected catalog entry, its managed config, and a legacy default config that points to the same source and old location. Conflicting legacy paths block the move. Update separate config copies and any custom log paths under the moved directory yourself. Retired paths stay reserved, so stale configs are refused even after another move. The stable `--profile ID` in scheduled commands remains valid. The app leaves the crontab and historical logs as they are.

After a move, inspect `status` and `snapshots` with the same profile ID and restore a sample file. If interrupted, rerun a normal command to trigger recovery. Preserve the pending journal and both paths if the app reports an ambiguous state. [Fixture walkthrough and recovery](docs/DEMO.md#manage-profile-acceptance)

## Command and configuration reference

Place `--profile ID` or `--config PATH` before the subcommand. They are mutually exclusive. `profiles` commands read the catalog and accept neither flag. `--help` works without a configuration file. This is a local terminal app with on-demand audits and explicitly scheduled backups.

The application directory is `linux-backup/` under `${XDG_CONFIG_HOME:-$HOME/.config}`. It contains `profiles.json` and `profiles/<id>.json`. The XDG path expands environment values and `~`; a relative value falls back to `~/.config`. IDs are independent of display names and list order. Keep the catalog and settings together. A manually edited directory path that disagrees with the catalog produces an error instead of silently changing a profile's target.

| Command | Action and options |
| --- | --- |
| `linux-backup` or `linux-backup menu` | Select a Backup Profile. |
| `linux-backup --help` or `linux-backup restore --help` | Show overall or per-command help. |
| `linux-backup profiles` | List stable IDs, display names, and sources. |
| `linux-backup profiles add` | Run the interactive Backup Profile wizard. |
| `linux-backup profiles status` | Review metadata for all registered Backup Profiles. |
| `linux-backup profiles audit (--ids ID [ID ...] \| --all) [--report PATH]` | Audit only the requested profiles. |
| `linux-backup --profile ID menu` | Open a Backup Profile's action menu directly. |
| `linux-backup --profile ID baseline [--replace]` | Approve the live files. Use `--replace` only when you intend to change approval. |
| `linux-backup --profile ID audit [--report PATH]` | Compare to approval and find available recovery versions. Optionally save a report at a new, safe path. |
| `linux-backup --profile ID backup` | Create one verified full or incremental snapshot. |
| `linux-backup --profile ID snapshots` | List completed snapshots with IDs, UTC dates, and file counts. |
| `linux-backup --profile ID restore SNAPSHOT_ID RELATIVE_FILE --output-dir DIRECTORY` | Export one relative file path from a completed snapshot. Quote paths containing spaces. |
| `linux-backup --profile ID status` | Check baseline, free space, latest verified snapshot, age, and latest attempt using metadata. |
| `linux-backup [--config PATH] setup` | Create or explicitly replace a legacy JSON config. |

Both entry points accept the same commands. For example, run `python3 file_audit_backup.py --config demo/config.json menu` from the checkout after running the legacy demo.

### Legacy configurations

Without a target flag, non-menu commands such as `linux-backup backup` still load the legacy `config.json` in the application directory. A missing config returns a clear error without prompting. `linux-backup setup` writes that default file after confirmation. `linux-backup --config /absolute/path/config.json backup` and `--config /absolute/path/config.json setup` use only that file, even if the catalog is corrupt. The **Default** Backup Profile is a copy of the validated settings at registration time. Relative paths resolve against the original config before copying. Later edits to the legacy config affect legacy commands. Use `--profile default` when you want the registered Backup Profile.

To configure by hand, copy `config.example.json` to the default location or to a path passed with `--config`. Use three separate directories. The paths in the shipped example are relative to the location where you save it.

| JSON field | Value |
| --- | --- |
| `source_dir` | Required. Existing readable and searchable directory. |
| `repository_dir` | Required. Separate local repository associated with that source's canonical path. Created on first write. Start with an empty destination for a new source. |
| `restore_dir` | Optional for existing configs. Setup asks for it, and the menu uses it when you press Enter at the destination prompt. |
| `minimum_free_mib` | Nonnegative number, default `100`. Free-space floor before copying and warning threshold in status. One MiB is 1,048,576 bytes. |
| `overdue_hours` | Positive number, default `26`. A backup older than this threshold, or no backup, is overdue. |

Directory values expand `~` and resolve relative to the **config file**, including under cron. The source, repository, and restore directory must be disjoint. Their paths may not go through symbolic links. Relative `--report` and `--output-dir` values use the **terminal's working directory**. Reports require a new filename. Numeric settings must be finite JSON numbers at most `1e12`. The scanner includes hidden and nested regular files and reports symbolic links and special files as skipped. It reports an unreadable source file as an error. Backups preserve baseline approval.

| Exit | Meaning |
| --- | --- |
| `0` | Operation complete, including audits with changes, menu exit or EOF, and setup declined explicitly. |
| `1` | Operational or config error, or setup ended before input was complete. Read stderr for the cause. |
| `2` | Invalid syntax. See `--help` or subcommand help. |
| `3` | Another process holds the repository writer lock. Retry later. |
| `130` | Interrupted with Ctrl+C. |

For a combined review, exit `0` means all requested profiles were evaluated. Findings such as changed files, low space, an overdue backup, or a previously failed attempt do not change a successful review's exit status. Exit `1` means at least one evaluation failed for an operational reason, or the catalog, ID, or report could not be used. Exit `3` applies when the only evaluation failures are retryable lock errors. Successful results remain visible alongside failures.

## Schedule backups and verify cron

Kali must be running when the job is due. A normal user crontab uses Kali's local timezone and skips missed runs while the VM is off. Snapshot and attempt times are ISO 8601 UTC (`+00:00`), and dated snapshot IDs use `Z` for UTC. Add a separate entry for each Backup Profile you want to schedule. Use the absolute installed command and a stable ID, never the menu number. If your catalog uses a custom `XDG_CONFIG_HOME`, set its absolute value in the job. Linux Backup never installs or edits cron entries. Make the log directory first.

```bash
sudo systemctl enable --now cron
systemctl is-active cron
command -v linux-backup
linux-backup profiles
mkdir -p "$HOME/.local/state/linux-backup"
crontab -e
```

Use your actual absolute paths and replace `PROFILE_ID` with the intended stable ID. The daily job runs at 18:00. The test example runs every minute and writes to a separate log. Quote paths containing spaces and write literal percent signs as `\%` in crontab commands. A legacy job may use `--config '/absolute/path/config.json'` in place of `--profile PROFILE_ID`.

```cron
0 18 * * * '/home/student/.local/bin/linux-backup' --profile PROFILE_ID backup >> '/home/student/.local/state/linux-backup/cron.log' 2>&1 # CIT244-DAILY
```

```cron
* * * * * '/home/student/.local/bin/linux-backup' --profile PROFILE_ID backup >> '/home/student/.local/state/linux-backup/cron-test.log' 2>&1 # CIT244-TEST
```

For the test, record the time and intended profile's snapshot list first. Add the test line and wait across a minute boundary without running a manual backup. Use the same profile ID in the checks below.

```bash
profile=PROFILE_ID
date --iso-8601=seconds
crontab -l
tail -n 20 "$HOME/.local/state/linux-backup/cron-test.log"
linux-backup --profile "$profile" snapshots
linux-backup --profile "$profile" status
journalctl -u cron --since '5 minutes ago' --no-pager
```

A genuine run leaves the profile name and `Verified backup published` in the redirected output, with a matching snapshot ID and UTC timestamp in the observed window. The journal can corroborate which job ran if readable. Remove only the line ending `# CIT244-TEST` with `crontab -e` and check `crontab -l` again. The legacy demo prints absolute `--config` cron examples for its isolated fixture. [Demonstration and evidence](docs/DEMO.md)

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
| Missing or disconnected source | Reconnect the storage and restore the original path. An unavailable source is not an empty folder or a list of deletions. |
| Duplicate or overlapping Backup Profile | Use a unique name and distinct source. Choose a repository and restore directory that do not contain or sit inside any registered path. |
| Wrong profile or unknown ID | Run `linux-backup profiles` and use the printed stable ID. The menu shows the selected name and full path. |
| An older profile still uses an ID-only folder | Choose **8 — View Profile Details** to locate its saved repository and restore destination. Readable suggestions apply when creating a new profile. |
| Invalid catalog or profile config | Read the named file and restore verified settings from a copy. Gather a fresh list after repairing it. Explicit legacy configs remain usable. |
| Incomplete audit or report-write error | Inspect the failed profile messages and exit code. Fix the unreadable source/config or choose a new report path outside all profile folders and settings. Repeat the review on demand. |
| No scheduled backup | Check that Kali stayed on, cron is active, the entry uses the intended ID and catalog, and the log directory is writable. Inspect the redirected log and journal. |

Keep the source quiet during a backup. If files change during copying, verification may fail and the run can be retried. The free-space floor is a threshold, and the disk can still fill during a copy. Retention is manual. Pause scheduled jobs and make sure no operation is using the repository before removing a deliberately selected whole snapshot directory or abandoned `.staging-*` directory. Preserve individual files and modes inside snapshots because files may share inodes. Same-disk backup is sufficient for mistakes in class. Recovery from failure of the source disk requires a separate storage device.

## Update and uninstall

From the Git clone, confirm `git status --short` is clean and verify `origin` points to GitHub. Pull the update, run the tests and demo on the updated source, then rebuild the installed app from that checkout. Confirm `pipx list` identifies the intended `linux-backup` installation before replacing it.

```bash
git pull --ff-only
python3 -m unittest discover -s tests -v
bash scripts/demo.sh
bash scripts/profile_demo.sh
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
bash scripts/profile_demo.sh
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
| [profiles.py](integrity_backup/profiles.py), [profile_menu.py](integrity_backup/profile_menu.py) | Stable Backup Profile IDs, registry validation and publication, legacy registration, selector, and wizard. |
| [reviews.py](integrity_backup/reviews.py) | Metadata-only status, selected audits, protected report paths, and per-profile outcome codes. |
| [config.py](integrity_backup/config.py), [config.example.json](config.example.json) | Interactive setup, defaults, directory and threshold validation, and an example config. |
| [service.py](integrity_backup/service.py) | Baselines, audits, approved-version lookup, rsync staging and verification, restore, and status. |
| [scanner.py](integrity_backup/scanner.py) | Streaming SHA-256 and file metadata capture for baselines and verification. |
| [repository.py](integrity_backup/repository.py) | Repository identity, writer lock, snapshot lookup, and attempt history. |
| [coordination.py](integrity_backup/coordination.py) | Shared/exclusive operation lock, durable state writes, and retired-path checks. |
| [management.py](integrity_backup/management.py) | Label updates, move previews, no-overwrite relocation, and journal recovery. |
| [manifests.py](integrity_backup/manifests.py) | JSON schemas, validation, timestamps, and atomic metadata writes. |
| [paths.py](integrity_backup/paths.py) | Containment, IDs, symlink rejection, and safe directory traversal. |
| [presentation.py](integrity_backup/presentation.py) | Terminal summaries and saved audit reports. |
| [demo.sh](scripts/demo.sh), [demo_workflow.py](scripts/demo_workflow.py) | Repeatable demo fixtures, assertions, and evidence output. |
| [profile_demo.sh](scripts/profile_demo.sh) | Isolated Backup Profile migration, switch, restore, and partial-review demo. |
| [install_launcher.py](scripts/install_launcher.py) | Kali desktop menu launcher for the installed executable. |
| [test_cli.py](tests/test_cli.py), [test_core.py](tests/test_core.py), [test_profiles.py](tests/test_profiles.py) | CLI, launcher, backup and restore, profile isolation, review safety, and compatibility regression tests. |
| [test_management.py](tests/test_management.py) | Profile management, interrupted transactions, relocation safety, and competing CLI subprocesses. |
| [pyproject.toml](pyproject.toml) | Package metadata and the `linux-backup` console entry point. |

## License and support

Linux Backup is MIT-licensed. The 2026 copyright holders are Jim Lloyd Mondragon, Shiela Mae Nonescan, Allysseus Durban, and Keana Rose Andoque. Contact jimlloyd.mondragon@wvsu.edu.ph or report a problem through GitHub. [MIT License](LICENSE) · [GitHub Issues](https://github.com/jinnnlm/Linux-Backup/issues)

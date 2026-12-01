# TraceBack

<img src="integrity_backup/gui/resources/traceback-icon.png" width="88" height="88" alt="TraceBack icon">

**File Integrity, Backup & Recovery** is a CIT 244 desktop application for Kali Linux. A Backup Profile protects one existing source folder. Create several profiles to audit, back up, and recover files from different locations. Each profile maintains its own approval, local repository, and recovery destination. The command line also supports unattended backups and administration.

TraceBack was previously named Linux Backup. The pipx distribution and settings directory still use `linux-backup`. Run `traceback` or `traceback-gui` to launch the app. The existing `linux-backup` and `linux-backup-gui` commands are equivalent aliases, so scheduled commands, profiles, approvals, and appearance settings carry over.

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

Use a normal Kali account in the Xfce desktop with Python 3.10 or newer. Your account needs read and search access to its source folders and write and search access to storage. Use a Linux filesystem that supports file modes and hard links. The GUI extra selects PySide6 `>=6.10.3,<6.11`. The 6.10.3 wheel supports CPython 3.9 through 3.14 and the x86-64 Linux wheel requires glibc 2.34 or newer. See the verification record for the tested combination. [PySide6 wheel metadata](https://pypi.org/project/PySide6/6.10.3/) · [Verification record](docs/VERIFICATION.md)

```bash
sudo apt update
sudo apt install git python3 python3-venv rsync cron pipx libxcb-cursor0
```

Clone the [Linux Backup repository](https://github.com/jinnnlm/Linux-Backup) and install from the clone.

```bash
git clone https://github.com/jinnnlm/Linux-Backup.git
cd Linux-Backup
pipx ensurepath
pipx install ".[gui]"
traceback --help
traceback
```

Run `traceback gui` to open the same window explicitly. If the command is absent from PATH, run `pipx ensurepath` and open a new terminal, or use its absolute path. pipx normally exposes commands in `~/.local/bin` and honors `PIPX_BIN_DIR`. On a server, `pipx install .` installs the commands without Qt. [pipx command reference](https://pipx.pypa.io/stable/docs/)

```bash
"${PIPX_BIN_DIR:-$HOME/.local/bin}/traceback-gui"
```

Run all application commands, pipx commands, tests, and `crontab -e` as your normal user. Use `sudo` for installing system packages and enabling the cron service.

## One-time setup

For a new profile, run `traceback` and select **Add Profile** on Overview. Enter a display name such as `Thesis Draft`, then browse to an existing source folder or enter its path. Your originals stay there. Repeat for each distinct folder you want to protect. For example, you could register `~/Documents/Research` and `~/Projects/Course Notes` if they exist and do not overlap.

```bash
traceback
```

You choose the display name, and TraceBack automatically generates a stable profile ID. For a new profile named `Thesis Draft`, the form suggests these paths. `PROFILE_ID` stands for the ID shown in the review.

| Setting | Suggested path |
| --- | --- |
| Backup repository | `~/Backups/LinuxBackup/Thesis-Draft-PROFILE_ID` |
| Restore destination | `~/Recovered/LinuxBackup/Thesis-Draft-PROFILE_ID` |

New defaults use `<readable-name>-<stable-id>`. The prefix keeps ASCII letters and digits, converts spaces and punctuation to hyphens, and uses `Profile` if normalization leaves no usable characters. The suffix is the full stable ID used by commands and cron. Existing Backup Profiles retain their stored paths. Open **Backup Profiles → View Details** to check the saved paths and copy the ID.

Accept the suggestions or edit either storage path. In **Advanced settings** the defaults are **100 MiB** minimum free space and **26 hours** before a backup is overdue. Select **Review Profile**, check the resolved paths, and choose **Save Profile** when ready. The app creates storage when needed.

Saving a profile records its settings. On Overview, open **More actions → Create / Replace Baseline** to approve the current file fingerprints and permissions. Select **Back Up Now** to store recoverable, verified contents. Keep storage separate from registered sources and other profiles' storage. Names that differ only by case, spacing, or Unicode normalization count as duplicates.

### Everyday launch

Run `traceback` from any directory. Choose a row on Overview or open the searchable **Current profile** picker with **Alt+P**. Type a name, path, or stable ID, then choose a result and activate **Switch Profile** or press Enter on the result. A valid legacy default configuration can register once as **Default** (`default`) when opening the registered-profile context. Its existing baseline, snapshots, and history stay in place.

```bash
cd "$HOME"
traceback
```

Use `traceback profiles` to find stable IDs for scripts or saved launch commands. Specify the selector before `gui` or `menu`. An explicit config opens a separate context with a deliberate switch to registered profiles.

```bash
traceback --profile PROFILE_ID gui
traceback --config /absolute/path/config.json gui
```

### Add TraceBack to the desktop applications menu

From the Git clone, run the helper and open **TraceBack** in Kali's applications menu. The helper updates the per-user `linux-backup.desktop` entry in place and installs the PNG under the app's XDG data directory. The entry uses the absolute installed `traceback-gui` executable when available and opens without a terminal. Pass the absolute path if needed. [Desktop Entry Exec rules](https://specifications.freedesktop.org/desktop-entry/latest/exec-variables.html)

```bash
python3 scripts/install_launcher.py
# Equivalent with an explicit executable path
python3 scripts/install_launcher.py "${PIPX_BIN_DIR:-$HOME/.local/bin}/traceback-gui"
```

## Desktop guide

| Page | Use it to |
| --- | --- |
| Overview | Search profiles, refresh backup metadata, back up or audit the visible selection, and inspect recent activity. Use **More actions** for approval, details, profile management, and recovery. |
| Backup Profiles | Search names, saved paths or stable IDs, filter by health, and open **View Details** or **Manage Profile**. |
| File Changes | Review the selected audit scope, filter recorded results by profile or change type, and recover an available approved version. |
| Backups & Recovery | Search snapshots by ID or date, choose a snapshot, and search its recorded paths. Review the output before restoring one file. |

Use **Appearance** in the header from any page. Dark is the initial theme, and the app remembers the theme and window geometry. **Help / About** shows the version, configuration location, documentation, and author credits.

Press **Ctrl+F** for a page's search. Filters apply to the loaded results. If a filter hides the active row, select a visible row before acting. For full values, use **View details**, double-click or press Enter on a supported row, or use **Ctrl+C** to copy a table cell. The snapshot ID identifies a backup. A file’s SHA-256 is the fingerprint recorded for its contents. [Desktop workflows and error handling](docs/GUI.md)

Drag a table header separator to resize its column. Text lines up at the left edge and file counts and sizes line up at the right. Date sorting uses the recorded instant, and size sorting uses bytes.

## Numbered menu controls

For legacy terminal access, run `traceback menu`. At **Select Backup Profile**, choose a listed number or use an action letter.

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
| 7 | Exit | Close the TraceBack menu. | None. |
| 8 | View Profile Details | Show the stable ID, directories, thresholds, and explicit backup command. | None. |
| 9 | Switch Profile | Return to the selector. | None. |
| 10 | Manage Profile | Rename the display label, move the backup repository, or change the restore destination. | Select a registered profile. Review and confirm changes. |

For a file directly inside the source, enter a name such as `example.txt`. A nested file uses a path such as `notes/example.txt`. Copy the full snapshot ID from the audit recommendation or snapshot list. For a restore, review the displayed ID, file, and destination before typing `yes`. Pressing Enter at the destination prompt uses the configured restore directory. An existing baseline is separate from your backups. Replace it only when you intend to approve the current source as the new reference.

For a first menu run, choose **1** to approve the source, **3** to create its first snapshot, **2** to audit, then **6** to check status. Each action returns to the menu. An invalid choice such as `abc` prompts again. A recoverable operation error appears on stderr and returns you to the menu. EOF closes the menu with exit `0`. Ctrl+C stops the application with exit `130`.

## First backup, audit, and restore

For a disposable CLI exercise, create a small working folder and use **A** in the legacy menu to register it. Note the profile ID printed after saving. For the graphical exercise, see the [desktop acceptance walkthrough](docs/DEMO.md#desktop-acceptance-on-kali-xfce).

```bash
practice=$(mktemp -d "$HOME/BackupPractice.XXXXXX")
printf 'My original content\n' > "$practice/example.txt"
printf '%s\n' "$practice"
traceback menu
```

Replace `PROFILE_ID` with the saved ID. If you already chose options **1** and **3**, proceed to the edit step.

```bash
profile=PROFILE_ID
traceback --profile "$profile" baseline
traceback --profile "$profile" backup
```

Edit the working file, save a second snapshot, and audit against the original baseline.

```bash
printf 'My edited content\n' > "$practice/example.txt"
traceback --profile "$profile" backup
traceback --profile "$profile" audit
traceback --profile "$profile" snapshots
```

The audit marks `example.txt` as `content-modified`. Its **Approved-version snapshot** is the older snapshot containing `My original content`. The **Latest verified backup** is the newer snapshot containing `My edited content`. Replace **`SNAPSHOT_ID`** in the restore command with the full ID shown beside **Approved-version snapshot** for `example.txt`.

```bash
output=$(mktemp -d "$HOME/BackupPracticeRecovered.XXXXXX")
traceback --profile "$profile" restore SNAPSHOT_ID example.txt --output-dir "$output"
cat "$output/example.txt"
traceback --profile "$profile" status
```

`cat` prints `My original content`. The restored file is independent of the snapshot and your working copy. A restore to an existing file gives an error. Editing the original does not create a snapshot until a manual or scheduled backup runs. New working files appear as added in audits until you deliberately approve a new baseline.

## Review multiple Backup Profiles

Overview shows metadata for every registered profile, and **File Changes → Audit Profiles** checks the selection you choose. In the legacy menu, **S — View All Profiles Status** reads configuration and repository metadata. It shows source availability, baseline, latest verified backup, age, and latest attempt for each profile. An older successful backup can remain available after a later failed attempt. An unavailable result indicates an error or missing information.

**U — Audit Selected Profiles** accepts numbers such as `1,3,5` or `All`. Blank input or `Q` cancels. Invalid choices are rejected as a whole and duplicate choices are checked once. Review the selected names and sources, then press Enter to audit without a report, type a report path, or enter `Q` to cancel. Each source is audited in sequence with observation timestamps and a separate summary. A failed audit reports **not evaluated** and leaves other selected results available. The distinct changed-path total counts a file once even when both its content and permissions changed. Ctrl+C marks unfinished profiles incomplete and exits with `130`.

The equivalent commands never prompt. Replace the example IDs with IDs from `traceback profiles`.

```bash
traceback profiles status
traceback profiles audit --ids PROFILE_ID_A PROFILE_ID_B
traceback profiles audit --all
traceback profiles audit --ids PROFILE_ID_A PROFILE_ID_B --report "$HOME/selected-audit.txt"
```

Use exactly one of `--ids` or `--all`. An explicit audit of an empty catalog fails. Use a new report filename outside all registered sources, repositories, restore destinations, and application settings. TraceBack checks the destination before scanning and again before saving. It refuses symlink paths, existing files, or a destination it cannot verify against the catalog. A missing source can still appear as an error in a combined report when its registered paths can be checked. A corrupt config can prevent that report from being saved. Completed audits with profile errors can produce a report and exit nonzero. An interrupted audit leaves its partial results on the terminal.

## Manage Profile

Open **10 Manage Profile** from a registered profile, or choose **M** at the selector and pick a listed profile. The submenu shows the stable ID, source, and saved paths. Choose **1** to rename the display label, **2** to change the backup repository, **3** to change the restore destination, or **4** to go back. An independent `--config` menu requires switching to a registered profile for management.

A label change keeps the stable ID and all directories. A storage change affects one profile and one directory per operation. The source stays in place. For an existing directory, a same-filesystem rename preserves its inode, permissions, and hard links. Use a new, complete profile directory with an existing writable parent. Even an empty folder or dangling link at the new location is refused. A missing or uninitialized repository must be reconnected or repaired first. If the restore folder has never been created, you can change its saved destination without moving any files.

```bash
traceback profiles rename PROFILE_ID "New Display Name"
traceback profiles move-storage PROFILE_ID --backup-dir /new/parent/Profile-ID --dry-run
traceback profiles move-storage PROFILE_ID --backup-dir /new/parent/Profile-ID --yes
traceback profiles move-storage PROFILE_ID --restore-dir /new/parent/Profile-ID --dry-run
traceback profiles move-storage PROFILE_ID --restore-dir /new/parent/Profile-ID --yes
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
| `traceback`, `traceback gui`, `traceback-gui` | Open the desktop window. |
| `traceback --profile ID gui` or `traceback --config PATH gui` | Open the window with a registered profile selected or an explicit JSON context. |
| `traceback-gui --profile ID` or `traceback-gui --config PATH` | Open the same selected context through the graphical entry point. |
| `traceback menu` | Open the legacy terminal selector. |
| `traceback --help` or `traceback restore --help` | Show overall or per-command help. |
| `traceback profiles` | List stable IDs, display names, and sources. |
| `traceback profiles add` | Run the interactive Backup Profile wizard. |
| `traceback profiles status` | Review metadata for all registered Backup Profiles. |
| `traceback profiles audit (--ids ID [ID ...] \| --all) [--report PATH]` | Audit only the requested profiles. |
| `traceback profiles rename ID "NAME"` | Change the display label. |
| `traceback profiles move-storage ID (--backup-dir PATH \| --restore-dir PATH) [--dry-run \| --yes]` | Review or apply a single storage relocation. |
| `traceback --profile ID menu` | Open a Backup Profile's action menu directly. |
| `traceback --config PATH menu` | Open the legacy action menu for an explicit config. |
| `traceback --profile ID baseline [--replace]` | Approve the live files. Use `--replace` only when you intend to change approval. |
| `traceback --profile ID audit [--report PATH]` | Compare to approval and find available recovery versions. Optionally save a report at a new, safe path. |
| `traceback --profile ID backup` | Create one verified full or incremental snapshot. |
| `traceback --profile ID snapshots` | List completed snapshots with IDs, UTC dates, and file counts. |
| `traceback --profile ID restore SNAPSHOT_ID RELATIVE_FILE --output-dir DIRECTORY` | Export one relative file path from a completed snapshot. Quote paths containing spaces. |
| `traceback --profile ID status` | Check baseline, free space, latest verified snapshot, age, and latest attempt using metadata. |
| `traceback [--config PATH] setup` | Create or explicitly replace a legacy JSON config. |

Both entry points accept the same commands. For example, run `python3 file_audit_backup.py --config demo/config.json menu` from the checkout after running the legacy demo.

### Legacy configurations

Without a target flag, non-menu commands such as `traceback backup` still load the legacy `config.json` in the application directory. A missing config returns a clear error without prompting. `traceback setup` writes that default file after confirmation. `traceback --config /absolute/path/config.json backup` and `--config /absolute/path/config.json setup` use only that file, even if the catalog is corrupt. The **Default** Backup Profile is a copy of the validated settings at registration time. Relative paths resolve against the original config before copying. Later edits to the legacy config affect legacy commands. Use `--profile default` when you want the registered Backup Profile.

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

Kali must be running when the job is due. A normal user crontab uses Kali's local timezone and skips missed runs while the VM is off. Snapshot and attempt times are ISO 8601 UTC (`+00:00`), and dated snapshot IDs use `Z` for UTC. Add a separate entry for each Backup Profile you want to schedule. Use the absolute installed command and a stable ID, never the menu number. If your catalog uses a custom `XDG_CONFIG_HOME`, set its absolute value in the job. TraceBack never installs or edits cron entries. Make the log directory first.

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
| `traceback: command not found` | Check `pipx list`, run `pipx ensurepath`, and open a new terminal. Use `"${PIPX_BIN_DIR:-$HOME/.local/bin}/traceback"` if PATH has yet to refresh. |
| Missing Qt, display, plugin, or launcher artwork | Run `traceback gui` in a terminal in the desktop session and read the diagnostic. See [Qt and launcher diagnosis](docs/GUI.md#qt-and-launcher-diagnosis). |
| `rsync is missing` | Install it in Kali with `sudo apt install rsync`. |
| Missing or invalid config | Run `traceback setup` or check your explicit JSON path and values. Confirm intentionally before replacing a config. |
| Missing or damaged baseline | Create a baseline only after reviewing the source. For damaged metadata, recover a known-good copy or deliberately use `baseline --replace` after reviewing the approved files. |
| Permission denied during scan or restore | Check file read and directory search/write permissions as the logged-in user. For VMware testing, copy to Kali's Linux filesystem first. |
| No matching approved version | Use another known-good backup if available. A newly added file has no prior approval. A newer backup can contain an edit. |
| Insufficient space or actual disk-full error | Check the target and free space. Free space or use separate storage. `status` still shows the latest verified snapshot if the repository is readable. Check stderr or the cron log if the attempt could not be written. |
| Repository busy | Wait for the other writer and retry. Leave `.lock` in place. |
| Restore output already exists | Use a new output directory or move the existing file after reviewing it. |
| Snapshot manifest or restore verification fails | Keep the damaged snapshot for inspection and restore from another known-good snapshot. If backup verification failed due to a changing source, quiet it and retry. |
| Snapshots unavailable after refresh | Read the diagnostic and check the repository connection, permissions, or named manifest. Refresh after correcting the issue, then select the snapshot again. |
| Missing or disconnected source | Reconnect the storage and restore the original path. An unavailable source is not an empty folder or a list of deletions. |
| Duplicate or overlapping Backup Profile | Use a unique name and distinct source. Choose a repository and restore directory that do not contain or sit inside any registered path. |
| Wrong profile or unknown ID | Run `traceback profiles` and use the printed stable ID. The menu shows the selected name and full path. |
| An older profile still uses an ID-only folder | Choose **8 — View Profile Details** to locate its saved repository and restore destination. Readable suggestions apply when creating a new profile. |
| Invalid catalog or profile config | Read the named file and restore verified settings from a copy. Gather a fresh list after repairing it. Explicit legacy configs remain usable. |
| Incomplete audit or report-write error | Inspect the failed profile messages and exit code. Fix the unreadable source/config or choose a new report path outside all profile folders and settings. Repeat the review on demand. |
| No scheduled backup | Check that Kali stayed on, cron is active, the entry uses the intended ID and catalog, and the log directory is writable. Inspect the redirected log and journal. |

Keep the source quiet during a backup. If files change during copying, verification may fail and the run can be retried. The free-space floor is a threshold, and the disk can still fill during a copy. Retention is manual. Pause scheduled jobs and make sure no operation is using the repository before removing a deliberately selected whole snapshot directory or abandoned `.staging-*` directory. Preserve individual files and modes inside snapshots because files may share inodes. Same-disk backup is sufficient for mistakes in class. Recovery from failure of the source disk requires a separate storage device.

## Update and uninstall

Close older sessions after their work finishes. From the Git clone, confirm `git status --short` is clean and verify `origin` points to GitHub. Pull the update and rebuild from that checkout. Windows source edits and commits reach a separately installed Kali app after its source is refreshed and the package is reinstalled.

```bash
git pull --ff-only
pipx install --force ".[gui]"
python3 scripts/install_launcher.py
traceback --help
traceback
```

Existing jobs that point to the pipx `linux-backup` executable continue to use the same settings. Update jobs that point to a separate outdated checkout if needed. For removal, remove this app's scheduled jobs using `crontab -e`, then run:

```bash
pipx uninstall linux-backup
rm -f -- "${XDG_DATA_HOME:-$HOME/.local/share}/applications/linux-backup.desktop"
rm -f -- "${XDG_DATA_HOME:-$HOME/.local/share}/linux-backup/traceback-icon.png"
rm -f -- "${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/64x64/apps/linux-backup.png"
```

These commands remove the installed program, desktop entry, and current or older launcher icon. Your settings, originals, snapshots, and recovered copies live separately.

## Development and VMware source transfer

The VMware share `/mnt/hgfs/CIT244-Linux-Backup` exposes the Windows working copy. Use the steps below to refresh a separate Kali test copy. Run `pipx install --force ".[gui]"` from that copy to update the installed command after verification.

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
python3 -m venv .venv
.venv/bin/python -m pip install ".[gui]"
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -v
bash scripts/demo.sh
bash scripts/profile_demo.sh
.venv/bin/traceback --config demo/config.json gui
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

After publishing a reviewed revision, verify `pipx install ".[gui]"`, `traceback --help`, and `traceback gui` from a fresh GitHub clone. The [proposal](docs/PROPOSAL.md), [design and requirement mapping](docs/DESIGN.md), [demo](docs/DEMO.md), and [verification record](docs/VERIFICATION.md) accompany the project.

## Source-file map

| File | Responsibility |
| --- | --- |
| [file_audit_backup.py](file_audit_backup.py) | Checkout entry point. Calls the same CLI as the installed commands. |
| [__init__.py](integrity_backup/__init__.py) | Display name, icon resource name, version, and legacy desktop identity. |
| [cli.py](integrity_backup/cli.py), [targets.py](integrity_backup/targets.py) | Lazy entry dispatch, legacy menu, exit codes, and guarded target resolution. |
| [desktop.py](integrity_backup/desktop.py) | Structured, noninteractive requests and reviews through the shared engine. |
| [window.py](integrity_backup/gui/window.py), [pages.py](integrity_backup/gui/pages.py), [dialogs.py](integrity_backup/gui/dialogs.py) | Desktop navigation, page content, confirmations, and workflow wiring. |
| [workers.py](integrity_backup/gui/workers.py), [widgets.py](integrity_backup/gui/widgets.py) | Background task lifetime, fixed page layout, aligned table painting, and stable selection and copying through sortable, searchable models. |
| [launch.py](integrity_backup/gui/launch.py), [theme.py](integrity_backup/gui/theme.py), [resources](integrity_backup/gui/resources/) | Dependency checks, themes, per-user preferences, help, icon, and license notices. |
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
| [test_desktop.py](tests/test_desktop.py), [test_gui.py](tests/test_gui.py) | Desktop adapter, launch boundaries, real backup/audit/restore, and Qt widget and worker integration. |
| [pyproject.toml](pyproject.toml) | `linux-backup` distribution metadata, GUI dependency, and both pairs of executable aliases. |

## License and support

TraceBack is MIT-licensed. The 2026 copyright holders are Jim Lloyd Mondragon, Shiela Mae Nonescan, Allysseus Durban, and Keana Rose Andoque. Contact jimlloyd.mondragon@wvsu.edu.ph or report a problem through GitHub. [MIT License](LICENSE) · [GitHub Issues](https://github.com/jinnnlm/Linux-Backup/issues)
